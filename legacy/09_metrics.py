# -*- coding: utf-8 -*-
"""09_metrics.py —— 成本与质量指标：token、延迟、相关性、完整性、越界词

用法：python 09_metrics.py [条数，默认 20]
输出：metrics.csv（逐条）+ 控制台汇总
"""
import csv
import json
import re
import sys
import time
from importlib import import_module

from langchain_core.callbacks import BaseCallbackHandler

ask_mod = import_module("05_ask")
ask = ask_mod.ask
main_llm = ask_mod.llm


class Usage(BaseCallbackHandler):
    """统计 LLM 的 token 用量"""

    def __init__(self):
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.calls = 0

    def on_llm_end(self, response, **kwargs):
        self.calls += 1
        usage = (response.llm_output or {}).get("token_usage") or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)

    def reset(self):
        self.prompt_tokens = self.completion_tokens = self.calls = 0


usage = Usage()
main_llm.callbacks = [usage]

JUDGE_PROMPT = """你在评估一个电商客服回答的质量。

用户问题：{q}
客服回答：{a}

请打分（1-5，5 最好），只输出 JSON：
{{"relevance": 分数, "completeness": 分数, "reason": "一句话"}}

relevance：答的是不是用户问的
completeness：该说的说全了没有（能不能解决问题）"""

# 越界词：出现即算“不忠实/越界”
OVERREACH = ["保证", "一定能", "绝对", "百分百", "放心买", "包退包换"]
MEDICAL = ["治好", "治愈", "消炎", "替代药", "停药"]


def judge(q: str, a: str) -> dict:
    """用独立实例做裁判，不污染统计"""
    from langchain_openai import ChatOpenAI
    import os
    j = ChatOpenAI(model="deepseek-chat", temperature=0,
                   api_key=os.getenv("DEEPSEEK_API_KEY"),
                   base_url=os.getenv("DEEPSEEK_BASE_URL"), timeout=20)
    try:
        raw = j.invoke(JUDGE_PROMPT.format(q=q, a=a)).content
        obj = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        return {"relevance": int(obj.get("relevance", 0)),
                "completeness": int(obj.get("completeness", 0))}
    except Exception:
        return {"relevance": 0, "completeness": 0}


def load_cases(n: int):
    cases = []
    with open("eval_set.json", encoding="utf-8") as f:
        for c in json.load(f):
            cases.append((c["q"], "u1"))
    return cases[:n]


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    cases = load_cases(n)
    rows = []

    for q, uid in cases:
        usage.reset()
        t0 = time.time()
        ans = ask(q, uid)
        cost = time.time() - t0
        score = judge(q, ans)
        overreach = any(w in ans for w in OVERREACH)
        medical = any(w in ans for w in MEDICAL)
        rows.append({
            "q": q, "answer": ans[:80],
            "latency_s": round(cost, 2),
            "tokens_in": usage.prompt_tokens, "tokens_out": usage.completion_tokens,
            "llm_calls": usage.calls,
            "relevance": score["relevance"], "completeness": score["completeness"],
            "overreach": int(overreach), "medical_claim": int(medical),
        })
        print(f"✓ {q[:22]:22} 延迟 {cost:5.2f}s  tokens {usage.prompt_tokens}/{usage.completion_tokens}  "
              f"相关 {score['relevance']} 完整 {score['completeness']}")

    with open("metrics.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    print("=" * 60)
    print(f"样本 {n} 条")
    print(f"平均延迟 {sum(r['latency_s'] for r in rows)/n:.2f} s")
    print(f"平均 token（入/出）{sum(r['tokens_in'] for r in rows)//n} / {sum(r['tokens_out'] for r in rows)//n}")
    print(f"平均 LLM 调用 {sum(r['llm_calls'] for r in rows)/n:.1f} 次/请求")
    print(f"相关性均分 {sum(r['relevance'] for r in rows)/n:.2f} / 5")
    print(f"完整性均分 {sum(r['completeness'] for r in rows)/n:.2f} / 5")
    print(f"越界词 {sum(r['overreach'] for r in rows)} 条，医疗断言 {sum(r['medical_claim'] for r in rows)} 条")
    print("明细见 metrics.csv")


if __name__ == "__main__":
    main()
