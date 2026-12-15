# -*- coding: utf-8 -*-
"""06_api.py —— 把 05_ask 包成 webhook 服务（对接第三方客服平台 / 天猫侧应用）

对接要点：
    ① 验签：platform 用 secret 对 body 做 HMAC-SHA256
    ② 幂等：同一条 msg_id 只处理一次
    ③ 超时：平台通常要求 5 秒内返回，超时降级转人工

本地调试：
    uvicorn 06_api:app --host 0.0.0.0 --port 8000
    curl -X POST http://127.0.0.1:8000/webhook/chat -H "Content-Type: application/json" ^
         -d "{\"msg_id\":\"m1\",\"user_id\":\"u1\",\"text\":\"适合敏感肌的化妆水有吗\"}"
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import time

from fastapi import FastAPI, HTTPException, Request
from dotenv import load_dotenv

from importlib import import_module

load_dotenv()
logging.basicConfig(filename="api.log", level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s")

ask_mod = import_module("05_ask")          # 复用 05_ask.ask
ask = ask_mod.ask

app = FastAPI(title="beauty-cs-agent")

SECRET = os.getenv("WEBHOOK_SECRET", "dev-secret")
TIMEOUT = 4.5                               # 留 0.5 秒给网络

# 幂等：msg_id -> 时间戳（简单内存版；多实例部署要换 Redis）
_seen: dict[str, float] = {}
_SEEN_TTL = 600


def verify_sign(raw: bytes, sign: str) -> bool:

    """
    验证签名函数
    :param raw: 原始数据的字节表示
    :param sign: 需要验证的签名字符串
    :return: 验证结果，True表示验证通过，False表示验证失败
    """
    if not sign:  # 检查签名是否为空
        return False
    # 使用HMAC-SHA256算法计算原始数据的期望签名
    expect = hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    # 使用恒定时间比较函数比较期望签名和提供的签名
    return hmac.compare_digest(expect, sign)


def is_duplicate(msg_id: str) -> bool:
    """
    检查消息ID是否重复，并维护一个已见消息ID的缓存，自动清理过期项
    参数:
        msg_id (str): 要检查的消息ID
    返回:
        bool: 如果消息ID已存在则返回True，否则返回False
    """
    now = time.time()
    for k, t in list(_seen.items()):        # 过期清理：遍历已见消息字典，移除超过TTL时间的条目
        if now - t > _SEEN_TTL:
            _seen.pop(k, None)
    if msg_id in _seen:                     # 检查消息ID是否已存在于缓存中
        return True
    _seen[msg_id] = now                     # 将新消息ID添加到缓存中，记录当前时间戳
    return False


# 导入FastAPI的装饰器，用于定义HTTP GET路由
@app.get("/health")
# 定义异步函数health，用于处理健康检查请求
async def health():
    # 返回健康状态响应，包含ok字段，值为True，表示服务正常运行
    return {"ok": True}


@app.post("/webhook/chat")
async def chat(req: Request):
    # 获取请求原始数据和签名
    raw = await req.body()
    sign = req.headers.get("X-Sign", "")

    # 验证签名，如果验证失败则抛出401未授权异常
    if not verify_sign(raw, sign):
        raise HTTPException(status_code=401, detail="bad signature")

    # 解析请求体JSON数据，如果为空则使用空字典
    body = json.loads(raw.decode("utf-8") or "{}")
    # 获取消息ID，如果不存在则为空字符串
    msg_id = body.get("msg_id") or ""
    # 获取用户ID，如果不存在则为匿名用户
    user_id = body.get("user_id") or "anon"
    # 获取用户输入的文本并去除首尾空格
    text = (body.get("text") or "").strip()
    # 获取商品ID（来自商品卡片）
    item_id = (body.get("extra") or {}).get("item_id")     # 商品卡片带的 id

    # 如果用户输入为空，返回空回复且不转人工
    if not text:
        return {"reply": "", "handoff": False}

    # 检查是否为重复消息，如果是则记录日志并返回空回复
    if msg_id and is_duplicate(msg_id):
        logging.info(f"dup msg_id={msg_id}")
        return {"reply": "", "handoff": False}             # 重复推送，不再回

    # 有 item_id 就当作“用户在问这款”
    q = f"{text}" if not item_id else f"{text}（商品ID:{item_id}）"

    try:
        reply = await asyncio.wait_for(asyncio.to_thread(ask, q, user_id), timeout=TIMEOUT)
    except asyncio.TimeoutError:
        logging.warning(f"timeout uid={user_id} q={q}")
        return {"reply": "稍等，我帮您叫一下人工客服。", "handoff": True}
    except Exception as e:
        logging.exception(f"ask failed: {e}")
        return {"reply": "系统开小差了，帮您转人工。", "handoff": True}

    handoff = "转人工" in reply or "转接人工" in reply
    logging.info(f"ok uid={user_id} q={q} handoff={handoff}")
    return {"reply": reply, "handoff": handoff}
