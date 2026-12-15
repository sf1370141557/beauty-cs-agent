# -*- coding: utf-8 -*-
"""tests/test_auth.py —— 身份与权限：JWT 员工 / 顾客 / 越权"""
from fastapi.testclient import TestClient

import main
from app import auth

client = TestClient(main.app)


def _post(q, headers=None):
    return client.post("/hub", json={"q": q}, headers=headers or {})


def test_admin_can_query_inventory():
    tok = auth.issue("E003", "admin")
    r = _post("库存 A19759056799", {"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert "可售" in r.json()["reply"]


def test_staff_l1_denied_inventory():
    tok = auth.issue("E001", "staff_l1")
    r = _post("库存 A19759056799", {"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert "权限" in r.json()["reply"]


def test_customer_denied_inventory():
    r = _post("库存 A19759056799", {"X-User-Id": "u1"})
    assert r.status_code == 200
    assert "只对内部开放" in r.json()["reply"]


def test_no_identity_rejected():
    assert _post("库存 A19759056799").status_code == 401


def test_bad_token_rejected():
    r = _post("库存 A19759056799", {"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401


def test_customer_own_order_only():
    ok = _post("订单 202611900031 到哪了", {"X-User-Id": "u2"}).json()["reply"]
    denied = _post("订单 202611900031 到哪了", {"X-User-Id": "u1"}).json()["reply"]
    assert "没查到" in denied
    assert "没查到" not in ok
