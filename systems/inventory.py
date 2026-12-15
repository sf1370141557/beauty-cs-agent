# -*- coding: utf-8 -*-
"""systems/inventory.py —— 库存系统（独立系统，对外只暴露 4 个函数）

规则：
    reserve  预占（下单就扣可售，防超卖）
    confirm  确认（支付后落账）
    release  释放（超时/取消退回）
    restock  补货（退货入库）

并发安全靠一条 SQL：UPDATE ... WHERE qty >= n（影响 0 行 = 不足）
幂等靠 inventory_reserves 的主键 (order_no, sku)
"""
import psycopg2
import psycopg2.extensions

from src.config import pg_dsn


def connect():
    conn = psycopg2.connect(**pg_dsn(), connect_timeout=5)
    conn.set_isolation_level(psycopg2.extensions.ISOLATION_LEVEL_READ_COMMITTED)
    return conn


def _where(sku, color=None, spec=None):
    conds, params = ["sku=%s"], [sku]
    if color:
        conds.append("coalesce(color,'')=%s")
        params.append(color)
    if spec:
        conds.append("coalesce(spec,'')=%s")
        params.append(spec)
    return " AND ".join(conds), params


def _get(cur, sku, color=None, spec=None):
    cond, params = _where(sku, color, spec)
    cur.execute(f"SELECT id, qty, reserved FROM inventory WHERE {cond} LIMIT 1", params)
    return cur.fetchone()


def reserve(order_no: str, sku: str, qty: int, color=None, spec=None) -> dict:
    """预占：扣可售，并记一条幂等键"""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM inventory_reserves WHERE order_no=%s AND sku=%s",
                    (order_no, sku))
        if cur.fetchone():                                  # 幂等：已预占过
            return {"ok": True, "msg": "already reserved"}

        cond, params = _where(sku, color, spec)
        cur.execute(f"""
            UPDATE inventory SET qty = qty - %s, reserved = reserved + %s, updated_at = now()
            WHERE {cond} AND qty >= %s
        """, [qty, qty] + params + [qty])

        if cur.rowcount == 0:                               # 库存不足
            conn.rollback()
            return {"ok": False, "code": "OUT_OF_STOCK",
                    "msg": f"{sku} 库存不足，需要 {qty}"}

        cur.execute("""
            INSERT INTO inventory_reserves(order_no, sku, qty, status)
            VALUES (%s, %s, %s, 'reserved')
        """, (order_no, sku, qty))
        conn.commit()
        return {"ok": True, "msg": "reserved"}
    finally:
        conn.close()


def confirm(order_no: str, sku: str) -> dict:
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE inventory_reserves SET status='confirmed'
            WHERE order_no=%s AND sku=%s AND status='reserved'
        """, (order_no, sku))
        # 可售在 reserve 时已扣，这里不改库存
        conn.commit()
        return {"ok": True, "msg": "confirmed"}
    finally:
        conn.close()


def release(order_no: str, sku: str, qty: int = 1) -> dict:
    """超时/取消：把预占退回去"""
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE inventory_reserves SET status='released'
            WHERE order_no=%s AND sku=%s AND status IN ('reserved','confirmed')
        """, (order_no, sku))
        if cur.rowcount == 0:
            conn.rollback()
            return {"ok": True, "msg": "nothing to release"}

        cur.execute("""
            UPDATE inventory SET qty = qty + %s, reserved = greatest(reserved - %s, 0),
                                updated_at = now()
            WHERE sku=%s
        """, (qty, qty, sku))
        conn.commit()
        return {"ok": True, "msg": "released"}
    finally:
        conn.close()


def restock(sku: str, qty: int, color=None, spec=None) -> dict:
    conn = connect()
    try:
        cur = conn.cursor()
        cond, params = _where(sku, color, spec)
        cur.execute(f"""UPDATE inventory SET qty = qty + %s, updated_at = now()
                        WHERE {cond}""", [qty] + params)
        conn.commit()
        return {"ok": cur.rowcount > 0, "msg": "restocked" if cur.rowcount else "sku not found"}
    finally:
        conn.close()


def query(sku: str, color=None, spec=None) -> dict:
    conn = connect()
    try:
        cur = conn.cursor()
        row = _get(cur, sku, color, spec)
        if not row:
            return {"ok": False, "msg": "sku not found"}
        _, qty, reserved = row
        return {"ok": True, "available": qty, "reserved": reserved, "sku": sku}
    finally:
        conn.close()
