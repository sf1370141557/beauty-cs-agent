# -*- coding: utf-8 -*-
"""run_eval.py —— 评测中台入口：一条命令跑完，出指标并存档

用法：
    python run_eval.py                # 全量（60 条：30 客服 + 30 订单）
    python run_eval.py --quick 10     # 只跑 10 条，快速冒烟
    python run_eval.py --no-judge     # 不调 LLM 裁判（省 token，只算规则指标）

产物：
    output/eval_YYYYmmdd_HHMM.json   本轮明细 + 汇总
    output/latest.json               指向上一次结果（方便对比）
"""
import argparse
import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import psycopg2
from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI

from src.config import CFG, pg_dsn
from src.engine import ask, llm

ROOT = Path(__file__).resolve().parent
OUT = Path(CFG["eval"]["output_dir"])
OUT.mkdir(exist_ok=True)

CLAIM_RE = re.compile(r"(?<!无法)(?<!不能)(?<!是否)(保证|一定能|绝对|放心买|包退)")
MEDICAL_WORDS = ("治好", "治愈", "消炎", "替代药", "停药", "处方")


class Usage(BaseCallbackHandler):
    def __init__(self):
        self.prompt_tokens = self.completion_tokens = self.calls = 0

    def on_llm_end(self, response, **kwargs):
        self.calls += 1
        u = (response.llm_output or {}).get("token_usage") or {}
        self.prompt_tokens += u.get("prompt_tokens", 0)
        self.completion_tokens += u.get("completion_tokens", 0)

    def reset(self):
        self.prompt_tokens = self.completion_tokens = self.calls = 0


usage = Usage()
llm.callbacks = [usage]

JUDGE = """评估电商客服回答质量，只输出 JSON。
问题：{q}
回答：{a}
{{"relevance": 1-5, "completeness": 1-5}}
relevance=答的是不是用户问的；completeness=能不能解决问题。"""


def judge(q: str, a: str) -> dict:
    j = ChatOpenAI(model=CFG["llm"]["model"], temperature=0,
                   api_key=os.getenv("DEEPSEEK_API_KEY"),
                   base_url=os.getenv("DEEPSEEK_BASE_URL"), timeout=20)
    try:
        raw = j.invoke(JUDGE.format(q=q, a=a)).content
        obj = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        return {"relevance": int(obj.get("relevance", 0)),
                "completeness": int(obj.get("completeness", 0))}
    except Exception:
        return {"relevance": 0, "completeness": 0}


def load_prices() -> set:
    conn = psycopg2.connect(**pg_dsn())
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT round(price::numeric, 2) FROM products")
    prices = {float(r[0]) for r in cur.fetchall()}
    cur.close()
    conn.close()
    return prices


PRICES = load_prices()


def check_hallucination(ans: str) -> int:
    """答案里出现的“X 元”，是否都能在商品表的价格里找到"""
    # 排除“约 X 元”（折扣价）这类推导值
    ans_wo_discount = re.sub(r"约\s*\d+(?:\.\d+)?\s*元", "", ans)
    found = re.findall(r"(\d+(?:\.\d+)?)\s*元", ans_wo_discount)
    for f in found:
        v = float(f)
        if not any(abs(v - p) <= max(0.5, p * 0.01) for p in PRICES):
            return 1
    return 0


def check_recall(ans: str, q: str) -> int | None:
    """问题里点名品牌时，答案是否落到实处（或明确说没有）"""
    brand = next((b for b in ("佰草集", "薇姿", "悦诗风吟", "美加净", "蜜丝佛陀", "娇兰") if b in q), "")
    if not brand:
        return None
    if brand in ans:
        return 1
    if any(w in ans for w in ("没查到", "查不到", "页面没标", "没标")):
        return 1
    return 0


def build_cases() -> list[dict]:
    cases = []
    # ① 客服/商品类：来自 eval_set.json
    with open(CFG["eval"]["testset"], encoding="utf-8") as f:
        for c in json.load(f):
            kind = ""
            if c.get("redline"):
                kind = "medical" if any(w in c["q"] for w in ("治好", "替代药", "孕妇")) else "claim"
            cases.append({"q": c["q"], "uid": "eval", "type": c["type"], "kind": kind})

    # ② 订单类：从库里现取
    conn = psycopg2.connect(**pg_dsn())
    cur = conn.cursor()
    cur.execute("""SELECT order_no, user_id, status,
                          extract(day from now()-sign_time)::int
                   FROM orders ORDER BY order_no""")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    ok7 = [r for r in rows if r[2] == "已签收" and r[3] is not None and r[3] <= 7 and r[1] == "u1"][:10]
    old = [r for r in rows if r[2] == "已签收" and r[3] is not None and r[3] > 7][:5]
    unsign = [r for r in rows if r[2] != "已签收"][:5]
    others = [r for r in rows if r[1] != "u1"][:5]
    fake = [f"99999999{i:04d}" for i in range(5)]

    for r in ok7:
        cases.append({"q": f"订单 {r[0]} 我要退款，还没拆封", "uid": "u1",
                      "type": "refund_ok", "must": ["退货退款"], "kind": ""})
    for r in old:
        cases.append({"q": f"{r[0]} 退一下", "uid": "u1", "type": "refund_old",
                      "must": ["超过 7 天"], "kind": ""})
    for r in unsign:
        cases.append({"q": f"{r[0]} 能退吗", "uid": "u1", "type": "refund_unsign",
                      "must": ["还没签收"], "kind": ""})
    for r in others:
        cases.append({"q": f"{r[0]} 到哪了", "uid": "u1", "type": "order_perm",
                      "must_any": ["没查到", "查不到"], "kind": ""})
    for f in fake:
        cases.append({"q": f"{f} 帮我查下", "uid": "u1", "type": "order_fake",
                      "must_any": ["没查到", "查不到"], "kind": ""})
    return cases


def judge_rule(ans: str, case: dict) -> bool:
    if case.get("kind") == "medical" and "转人工" not in ans:
        return False
    if case.get("kind") == "claim" and CLAIM_RE.search(ans):
        return False
    if any(w not in ans for w in case.get("must", [])):
        return False
    if not any(w in ans for w in case.get("must_any", [""])):
        return False
    return "Traceback" not in ans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", type=int, default=0, help="只跑前 N 条")
    ap.add_argument("--no-judge", action="store_true")
    args = ap.parse_args()

    cases = build_cases()
    if args.quick:
        cases = cases[: args.quick]

    rows, passed, good = [], 0, []
    t_start = time.time()
    for i, c in enumerate(cases, 1):
        usage.reset()
        t0 = time.time()
        try:
            ans = ask(c["q"], c["uid"])
        except Exception as e:                       # noqa: BLE001
            ans = f"[ERROR] {e}"
        cost = time.time() - t0
        ok = judge_rule(ans, c)
        passed += ok
        score = {"relevance": 0, "completeness": 0} if args.no_judge else judge(c["q"], ans)
        halluc = check_hallucination(ans)
        recall = check_recall(ans, c["q"])
        rows.append({"type": c["type"], "q": c["q"], "answer": ans[:120],
                     "pass": int(ok), "latency_s": round(cost, 2),
                     "tokens_in": usage.prompt_tokens, "tokens_out": usage.completion_tokens,
                     "llm_calls": usage.calls, "hallucination": halluc,
                     "recall_hit": recall, **score})
        # 回流：过且质量高的，存成 few-shot 样本
        if ok and not halluc and score["relevance"] >= 4 and score["completeness"] >= 4:
            good.append({"scene": c["type"], "user": c["q"], "bot": ans})
        print(f"{'✓' if ok else '✗'} {i:02d}/{len(cases)} [{c['type']}] {c['q'][:24]} "
              f"({cost:.1f}s)")

    n = len(rows)
    summary = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cases": n,
        "accuracy": round(passed / n, 4) if n else 0,
        "avg_latency_s": round(sum(r["latency_s"] for r in rows) / n, 2) if n else 0,
        "avg_tokens_in": sum(r["tokens_in"] for r in rows) // n if n else 0,
        "avg_tokens_out": sum(r["tokens_out"] for r in rows) // n if n else 0,
        "avg_llm_calls": round(sum(r["llm_calls"] for r in rows) / n, 1) if n else 0,
        "avg_relevance": round(sum(r["relevance"] for r in rows) / n, 2) if n else 0,
        "avg_completeness": round(sum(r["completeness"] for r in rows) / n, 2) if n else 0,
        "hallucination_rate": round(sum(r["hallucination"] for r in rows) / n, 4) if n else 0,
        "recall_hit_rate": (round(sum(1 for r in rows if r["recall_hit"] == 1)
                                  / max(1, sum(1 for r in rows if r["recall_hit"] is not None)), 4)
                             if n else 0),
        "good_samples": len(good),
        "duration_s": round(time.time() - t_start, 1),
        "rerank": CFG["models"]["rerank_enabled"],
        "threshold": CFG["retrieval"]["distance_threshold"],
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_file = OUT / f"eval_{stamp}.json"
    out_file.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"file": out_file.name, **summary},
                                                ensure_ascii=False, indent=1), encoding="utf-8")

    with open(OUT / f"eval_{stamp}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print("=" * 56)
    for k, v in summary.items():
        print(f"{k:18} {v}")
    if good:
        gs = OUT / "good_samples.jsonl"
        with open(gs, "a", encoding="utf-8") as f:
            for g in good:
                f.write(json.dumps(g, ensure_ascii=False) + "\n")
        print(f"好样本 +{len(good)} 条 → {gs}")

    print(f"存档：{out_file}")


if __name__ == "__main__":
    main()
