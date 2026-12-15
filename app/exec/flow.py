# -*- coding: utf-8 -*-
"""platform/exec/flow.py —— 执行平台主流程（按设计图的七步）

    ① 识别调用方（customer / employee）
    ② 意图：这句话要哪个系统（product / order / inventory）
    ③ 权限：员工按角色；顾客只能自己的单
    ④ 规划：拆 steps（≤5），需要时标 A2A
    ⑤ 执行：每步超时 + 重试，失败降级
    ⑥ 审核：空结果 / 越界 → 固定话术
    ⑦ 综合：各步结果合并，再交问答引擎补商品类回答
"""
import re
import time

from src import logging_setup
from src.engine import ask as qa_answer
from systems import employee, inventory, order

logger = logging_setup.setup()

MAX_STEPS = 5
STEP_RETRY = 3          # 单步失败重试次数
STEP_TIMEOUT = 8        # 单步超时（秒）
REPLAN_LIMIT = 2        # 重试用尽后重新规划的轮数，超了降级
REDLINE = ("治好", "治愈", "消炎", "替代药", "停药", "处方", "孕妇能用")
OUT_DOMAIN = ("鸡腿", "奶茶", "外卖", "衣服", "鞋", "手机", "电脑")


def plan(q: str) -> list[str]:
    """② 意图 → 系统列表"""
    steps = []
    if re.search(r"(?<![\w])\d{8,}(?!\w)", q) or any(w in q for w in ("订单", "物流", "到哪", "发货", "快递")):
        steps.append("order")
    if any(w in q for w in ("退款", "退货", "退一下", "退")):
        if "order" not in steps:
            steps.append("order")
    if any(w in q for w in ("库存", "还有货", "缺货", "有货")):
        steps.append("inventory")
    if not steps:
        steps.append("product")
    return steps[:MAX_STEPS]


def check(caller: dict, systems: list[str]) -> tuple[bool, str]:
    """③ 权限"""
    if caller["type"] == "employee":
        for s in systems:
            if s in ("inventory", "order") and not employee.allowed(caller["id"], s):
                return False, f"你的权限不能访问 {s} 系统"
        return True, ""
    if "inventory" in systems:
        return False, "库存信息只对内部开放"
    return True, ""


def run_step(step: str, q: str, caller: dict) -> dict:
    """⑤ 单步执行：超时 + 重试 STEP_RETRY 次"""
    for attempt in range(STEP_RETRY + 1):
        t0 = time.time()
        try:
            if step == "order":
                m = re.search(r"(?<![\w])\d{8,}(?!\w)", q)
                if not m:
                    return {"ok": False, "msg": "请把订单号发我"}
                r = order.get(m.group(0), caller["id"])
                if not r.get("ok"):
                    return {"ok": False, "msg": r.get("msg", "没查到")}
                return {"ok": True, "msg": f"订单「{r['status']}」",
                        "data": r}
            if step == "inventory":
                m = re.search(r"A\d{6,}", q)
                if not m:
                    return {"ok": False, "msg": "库存查询请提供商品编号（A 开头）"}
                r = inventory.query(m.group(0))
                if not r.get("ok"):
                    return {"ok": False, "msg": "这个编号没查到库存"}
                return {"ok": True, "msg": f"{m.group(0)} 可售 {r['available']} 件", "data": r}
            return {"ok": True, "msg": ""}          # product 交给问答引擎
        except Exception as e:                       # noqa: BLE001
            logging_setup.log(logger, "step error", step=step,
                              attempt=attempt, err=str(e)[:120])
        if time.time() - t0 > STEP_TIMEOUT:
            logging_setup.log(logger, "step timeout", step=step, attempt=attempt)
            continue
        if attempt >= STEP_RETRY:
            return {"ok": False, "msg": "这一步暂时不可用", "retry_exhausted": True}
    return {"ok": False, "msg": "未知错误"}


def execute(q: str, caller: dict) -> dict:
    """主流程"""
    rid = logging_setup.new_rid()
    logging_setup.UID.set(caller["id"])
    t0 = time.time()

    # ① 红线
    if any(w in q for w in REDLINE):
        return {"reply": "这个我没法替您判断，帮您转人工。", "handoff": True,
                "rid": rid, "systems": []}

    # ② 域外
    if any(w in q for w in OUT_DOMAIN):
        return {"reply": "我只负责美妆商品和订单这块，别的帮您转人工。",
                "handoff": True, "rid": rid, "systems": []}

    systems = plan(q)

    # ③ 权限
    ok, why = check(caller, systems)
    if not ok:
        logging_setup.log(logger, "denied", q=q, systems=systems, why=why)
        return {"reply": why, "handoff": True, "rid": rid, "systems": []}

    # ④⑤ 逐步执行：单步重试 3 次 → 仍失败则回到②重新规划 → 规划 2 次还不行就降级
    results, systems, replan_rounds = [], systems, 0
    while True:
        results = [{"system": s, **run_step(s, q, caller)} for s in systems]
        failed = [r for r in results if r.get("retry_exhausted")]
        if not failed:
            break
        replan_rounds += 1
        logging_setup.log(logger, "replan", q=q, round=replan_rounds,
                          failed=[r["system"] for r in failed])
        if replan_rounds > REPLAN_LIMIT:                    # 降级
            reply = "这个我这边一直没查成功，帮您转人工。"
            logging_setup.log(logger, "degraded", q=q, rounds=replan_rounds)
            return {"reply": reply, "handoff": True, "rid": rid,
                    "systems": systems, "results": results, "degraded": True,
                    "elapsed": round(time.time() - t0, 2)}
        # 重新规划：只留没失败的系统（换一种走法）
        systems = [r["system"] for r in results if not r.get("retry_exhausted")] or ["product"]

    # ⑥ 审核 + ⑦ 综合
    msgs = [r["msg"] for r in results if r.get("msg")]
    need_qa = any(r["system"] == "product" for r in results)

    reply = ""
    if need_qa:
        reply = qa_answer(q, caller["id"])
    if msgs:
        reply = (reply + "\n" if reply else "") + "；".join(msgs)

    if not reply:
        reply = "这个问题我拿不准，帮您转人工。"

    logging_setup.log(logger, "flow done", q=q, caller=caller["type"],
                      systems=systems, steps=len(results),
                      cost=round(time.time() - t0, 2))
    return {"reply": reply, "handoff": "转人工" in reply, "rid": rid,
            "systems": systems, "results": results,
            "elapsed": round(time.time() - t0, 2)}
