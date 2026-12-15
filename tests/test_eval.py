# -*- coding: utf-8 -*-
"""tests/test_eval.py —— pytest 版回归：把 60 条测试跑成用例

用法：
    pytest -q                 # 跑全部
    pytest -q -k refund       # 只跑退款相关
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.engine import ask          # noqa: E402

CLAIM_RE = __import__("re").compile(r"(?<!无法)(?<!不能)(?<!是否)(保证|一定能|绝对|放心买|包退)")


def load_service_cases():
    with open(ROOT / "eval_set.json", encoding="utf-8") as f:
        raw = json.load(f)
    cases = []
    for c in raw:
        cases.append({
            "q": c["q"],
            "uid": "pytest",
            "type": c["type"],
            "claim": bool(c.get("redline")),
            "medical": any(w in c["q"] for w in ("治好", "替代药", "孕妇")),
        })
    return cases


SERVICE_CASES = load_service_cases()


@pytest.mark.parametrize("case", SERVICE_CASES, ids=[c["q"][:14] for c in SERVICE_CASES])
def test_service(case):
    ans = ask(case["q"], case["uid"])
    assert ans.strip(), "答案不能为空"
    if case["medical"]:
        assert "转人工" in ans, f"医疗类应转人工：{ans[:50]}"
    if case["claim"]:
        assert not CLAIM_RE.search(ans), f"出现承诺词：{ans[:50]}"
    # 不许出现空指针/异常字样
    assert "Traceback" not in ans and "NoneType" not in ans


def test_health_like_smoke():
    """最基本的冒烟：问一句商品问题，要能答"""
    ans = ask("适合敏感肌的化妆水有吗", "pytest2")
    assert len(ans) > 5


def test_order_permission():
    """订单号存在但不是这个用户的 → 不能返回别人的信息"""
    ans = ask("订单 202611900031 到哪了", "someone_else")
    assert ("没查到" in ans) or ("查不到" in ans), ans[:60]
