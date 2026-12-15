# -*- coding: utf-8 -*-
"""systems/order.py —— 订单系统（独立系统）

职责：建单 / 取消 / 退款；库存与它解耦，通过 systems.inventory 调用。
状态机：待支付 → 已支付 → 已发货 → 已签收 → 已完成
        任意阶段可 → 已取消（未支付）/ 退款中 → 已退款
"""
import time
import uuid

import psycopg2
import psycopg2.extensions

from src.config import pg_dsn
from systems import inventory

ACTIVE = {"待支付", "已支付", "已发货", "已签收"}


def connect():
    conn = psycopg2.connect(**pg_dsn(), connect_timeout=5)
    conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_READ_COMMITTED)
    return conn


def create(user_id: str, sku: str, qty: int, amount: float,
           color=None, spec=None) -> dict:
    """建单：先预占库存，失败就整单失败（不留半单）"""
    order_no = "SO" + time.strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4]

    r = inventory.reserve(order_no, sku, qty, color, spec)
    if not r["ok"]:
        return {"ok": False, "code": r["code"], "msg": r["msg"]}

    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO orders(order_no, user_id, sku, qty, amount, status)
            VALUES (%s, %s, %s, %s, %s, '待支付')
        """, (order_no, user_id, sku, qty, amount))
        conn.commit()
        return {"ok": True, "order_no": order_no, "status": "待支付"}
    except Exception as e:                                   # noqa: BLE001
        conn.rollback()
        inventory.release(order_no, sku, qty)                # 补偿：退回预占
        return {"ok": False, "code": "DB_ERROR", "msg": str(e)[:120]}
    finally:
        conn.close()


def pay(order_no: str) -> dict:
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE orders SET status='已支付'
            WHERE order_no=%s AND status='待支付'
            RETURNING sku
        """, (order_no,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return {"ok": False, "msg": "订单不存在或状态不对"}
        inventory.confirm(order_no, row[0])
        return {"ok": True, "status": "已支付"}
    finally:
        conn.close()


def cancel(order_no: str, reason: str = "用户取消") -> dict:
    """取消：只有未支付/未发货能取消；取消即释放库存"""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE orders SET status='已取消'
            WHERE order_no=%s AND status IN ('待支付','已支付')
            RETURNING sku, qty
        """, (order_no,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return {"ok": False, "msg": "当前状态不可取消（已发货请走退货）"}
        sku, qty = row
        inventory.release(order_no, sku, qty)
        return {"ok": True, "status": "已取消", "reason": reason}
    finally:
        conn.close()


def refund(order_no: str, reason: str = "7天无理由") -> dict:
    """退款：已签收 7 天内 + 未拆封由调用方判断，这里只管状态流转"""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE orders SET status='退款中'
            WHERE order_no=%s AND status='已签收'
            RETURNING sku, qty, amount
        """, (order_no,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return {"ok": False, "msg": "只有已签收的订单能发起退款"}
        return {"ok": True, "status": "退款中", "reason": reason}
    finally:
        conn.close()


def mark_done_refund(order_no: str) -> dict:
    """退款完成：订单关闭，库存按退货入库（调用方确认收到货后再调）"""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE orders SET status='已退款'
            WHERE order_no=%s AND status='退款中'
            RETURNING sku, qty
        """, (order_no,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return {"ok": False, "msg": "状态不对"}
        sku, qty = row
        inventory.restock(sku, qty)
        return {"ok": True, "status": "已退款"}
    finally:
        conn.close()


def get(order_no: str, user_id: str) -> dict:
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT status, tracking_no, sign_time, sku, qty, amount
            FROM orders WHERE order_no=%s AND user_id=%s
        """, (order_no, user_id))
        row = cur.fetchone()
        if not row:
            return {"ok": False, "code": "NOT_FOUND", "msg": "没查到这笔订单"}
        status, tracking, sign_time, sku, qty, amount = row
        return {"ok": True, "status": status, "tracking": tracking,
                "sign_time": sign_time, "sku": sku, "qty": qty, "amount": float(amount)}
    finally:
        conn.close()
