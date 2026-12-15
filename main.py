# -*- coding: utf-8 -*-
"""main.py —— 服务入口：/ask 单轮、/webhook/chat 平台回调、/health 健康检查

启动：
    uvicorn main:app --host 0.0.0.0 --port 8000
"""
import asyncio
import hashlib
import hmac
import json
import os
import time

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

from src import logging_setup
from src.config import CFG
from src.engine import ask, get_last_hits
from app import auth
from app.exec import flow

logger = logging_setup.setup()
app = FastAPI(title=CFG["app"]["name"], version=CFG["app"]["version"])

SECRET = os.getenv("WEBHOOK_SECRET", "")
TIMEOUT = float(CFG["service"]["webhook_timeout"])
_seen: dict[str, float] = {}
_SEEN_TTL = int(CFG["service"]["idempotency_ttl"])
START = time.time()


class AskIn(BaseModel):
    q: str
    user_id: str = "u1"


@app.get("/health")
async def health():
    return {
        "ok": True,
        "app": CFG["app"]["name"],
        "version": CFG["app"]["version"],
        "uptime_s": round(time.time() - START, 1),
        "rerank": CFG["models"]["rerank_enabled"],
    }


@app.post("/ask")
async def ask_api(body: AskIn):
    rid = logging_setup.new_rid()
    logging_setup.UID.set(body.user_id)
    t0 = time.time()
    try:
        reply = await asyncio.wait_for(asyncio.to_thread(ask, body.q, body.user_id), timeout=30)
    except asyncio.TimeoutError:
        logging_setup.log(logger, "ask timeout", q=body.q, cost=round(time.time() - t0, 2))
        return {"reply": "有点慢，帮您转人工。", "handoff": True, "rid": rid}
    logging_setup.log(logger, "ask ok", q=body.q, cost=round(time.time() - t0, 2))
    return {"reply": reply, "handoff": "转人工" in reply, "rid": rid,
            "sources": get_last_hits(body.user_id)}


def _verify(raw: bytes, sign: str) -> bool:
    if not SECRET:
        return True                       # 本地调试不验签；生产必须配 WEBHOOK_SECRET
    expect = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expect, sign)


def _is_dup(msg_id: str) -> bool:
    now = time.time()
    for k, t in list(_seen.items()):
        if now - t > _SEEN_TTL:
            _seen.pop(k, None)
    if msg_id in _seen:
        return True
    _seen[msg_id] = now
    return False


class HubIn(BaseModel):
    q: str


@app.post("/hub")
async def hub_api(body: HubIn, authorization: str | None = Header(default=None),
                  x_user_id: str | None = Header(default=None)):
    """中控平台入口：身份 → 判系统 → 权限 → 执行 → 审核

    · 员工：Authorization: Bearer <JWT>
    · 顾客：X-User-Id（由客服平台转发）
    """
    if authorization:
        caller = auth.employee_from_header(authorization)
    else:
        caller = auth.customer_from_header(x_user_id)

    r = await asyncio.to_thread(flow.execute, body.q, caller)

    # 中控没给出答复时，交给问答引擎（商品类）
    if not r["reply"]:
        r["reply"] = await asyncio.to_thread(ask, body.q, caller["id"])
    return r


@app.post("/webhook/chat")
async def webhook(req: Request):
    raw = await req.body()
    if not _verify(raw, req.headers.get("X-Sign", "")):
        raise HTTPException(status_code=401, detail="bad signature")

    body = json.loads(raw.decode("utf-8") or "{}")
    msg_id = body.get("msg_id", "")
    user_id = body.get("user_id", "anon")
    text = (body.get("text") or "").strip()
    item_id = (body.get("extra") or {}).get("item_id")

    if not text:
        return {"reply": "", "handoff": False}
    if msg_id and _is_dup(msg_id):
        return {"reply": "", "handoff": False}

    rid = logging_setup.new_rid()
    logging_setup.UID.set(user_id)
    q = text if not item_id else f"{text}（商品ID:{item_id}）"

    try:
        reply = await asyncio.wait_for(asyncio.to_thread(ask, q, user_id), timeout=TIMEOUT)
    except asyncio.TimeoutError:
        logging_setup.log(logger, "webhook timeout", q=q)
        return {"reply": "稍等，我帮您叫一下人工客服。", "handoff": True, "rid": rid}
    except Exception as e:                       # noqa: BLE001
        logging_setup.log(logger, "webhook error", q=q, err=str(e)[:200])
        return {"reply": "系统开小差了，帮您转人工。", "handoff": True, "rid": rid}

    return {"reply": reply, "handoff": "转人工" in reply, "rid": rid}
