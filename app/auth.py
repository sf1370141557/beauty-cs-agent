# -*- coding: utf-8 -*-
"""app/auth.py —— 身份认证：员工用 JWT，顾客用平台下发的 user_id

为什么要 JWT：不能让客户端自己填 caller_type=employee 就当真。
签发（登录时）→ 客户端持有 → 每次请求验签 → 取出 subject/role
"""
import os
import time

import jwt
from fastapi import Header, HTTPException

SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
ALG = "HS256"
TTL = 3600


def issue(employee_id: str, role: str) -> str:
    """登录成功后签发"""
    payload = {"sub": employee_id, "role": role,
               "iat": int(time.time()), "exp": int(time.time()) + TTL}
    return jwt.encode(payload, SECRET, algorithm=ALG)


def verify(token: str) -> dict:
    """验签；过期/篡改都会抛"""
    try:
        return jwt.decode(token, SECRET, algorithms=[ALG])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token 已过期")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="token 无效")


def employee_from_header(authorization: str | None = Header(default=None)) -> dict:
    """FastAPI 依赖：从 Authorization: Bearer xxx 取员工身份"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="缺 Authorization: Bearer <token>")
    claims = verify(authorization.removeprefix("Bearer ").strip())
    return {"type": "employee", "id": claims["sub"], "role": claims.get("role")}


def customer_from_header(x_user_id: str | None = Header(default=None)) -> dict:
    """顾客：由客服平台转发时带 user_id（生产环境应校验平台签名）"""
    if not x_user_id:
        raise HTTPException(status_code=401, detail="缺 X-User-Id")
    return {"type": "customer", "id": x_user_id}
