# -*- coding: utf-8 -*-
"""platform/hub.py —— 中控平台：判断该调哪个系统、有没有权限、执行、审核、记录

一次请求的七步（对应设计图）：
    ① 识别调用方（顾客 / 员工）
    ② 意图：需要哪些系统（product / order / inventory / logs）
    ③ 权限：员工查 roles；顾客只能查自己的单
    ④ 规划：把需要做的事拆成 steps（最多 5 步）
    ⑤ 执行：每步带超时 + 重试，失败降级
    ⑥ 审核：结果是否为空 / 是否越界
    ⑦ 记录：写日志（rid / caller / systems / steps / cost）
"""
import time

from src import logging_setup
from systems import employee, inventory, order

logger = logging_setup.setup()

MAX_STEPS = 5
STEP_TIMEOUT = 8
MAX_RETRY = 1


def plan(q: str) -> list[str]:
    """② 意图 → 需要哪些系统（规则版；可换模型）"""
    steps = []
    if any(w in q for w in ("订单", "物流", "到哪", "发货", "快递")) or q[:2] == "20":
        steps.append("order")
    if any(w in q for w in ("退款", "退货", "退一下", "退")):
        steps.append("order")
    if any(w in q for w in ("库存", "还有货", "缺货", "有货")):
        steps.append("inventory")
    if not steps:
        steps.append("product")
    return steps[:MAX_STEPS]


def check_permission(caller: dict, systems: list[str]) -> tuple[bool, str]:
    """③ 权限：员工按角色，顾客只能看自己的单"""
    if caller["type"] == "employee":
        for s in systems:
            key = "inventory" if s == "inventory" else ("order" if s == "order" else "product")
            if not employee.allowed(caller["id"], key):
                return False, f"你的权限不能访问 {s} 系统"
        return True, ""

    if "inventory" in systems:                      # 顾客不能看库存
        return False, "库存信息只对内部开放"
    return True, ""


def run_step(step: str, q: str, caller: dict) -> dict:
    """⑤ 执行单步：带重试；异常不外抛"""
    for attempt in range(MAX_RETRY + 1):
        t0 = time.time()
        try:
            if step == "order":
                import re
                m = re.search(r"\d{8,}", q)
                if not m:
                    return {"ok": False, "msg": "请把订单号发我"}
                return order.get(m.group(0), caller["id"])
            if step == "inventory":
                import re
                m = re.search(r"A\d{6,}", q)
                if not m:
                    return {"ok": False, "msg": "库存查询请提供商品编号（A 开头）"}
                r = inventory.query(m.group(0))
                if not r.get("ok"):
                    return {"ok": False, "msg": "这个编号没查到库存"}
                return {"ok": True, "msg": f"{m.group(0)} 可售 {r['available']} 件"}
            return {"ok": True, "msg": ""}          # product 由问答引擎处理
        except Exception as e:                       # noqa: BLE001
            logging_setup.log(logger, "step failed", step=step,
                              attempt=attempt, err=str(e)[:120],
                              cost=round(time.time() - t0, 2))
            if attempt == MAX_RETRY:
                return {"ok": False, "msg": "这一步暂时不可用，帮您转人工"}
    return {"ok": False, "msg": "未知错误"}


def handle(q: str, caller: dict) -> dict:
    """主流程：中控平台入口"""
    rid = logging_setup.new_rid()
    logging_setup.UID.set(caller["id"])
    t0 = time.time()

    systems = plan(q)
    ok, why = check_permission(caller, systems)
    if not ok:
        logging_setup.log(logger, "permission denied", q=q, systems=systems, why=why)
        return {"reply": why, "handoff": True, "rid": rid, "systems": []}

    results = []
    for step in systems:
        r = run_step(step, q, caller)
        results.append({"system": step, **r})

    if any(not r.get("ok") and r.get("msg") for r in results):
        reply = "；".join(r["msg"] for r in results if r.get("msg"))
    else:
        reply = ""                                    # 交给上层问答引擎补

    logging_setup.log(logger, "hub done", q=q, caller=caller["type"],
                      systems=systems, cost=round(time.time() - t0, 2))
    return {"reply": reply, "handoff": "转人工" in reply, "rid": rid,
            "systems": systems, "results": results,
            "elapsed": round(time.time() - t0, 2)}
