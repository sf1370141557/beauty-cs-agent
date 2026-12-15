# -*- coding: utf-8 -*-
"""systems/employee.py —— 员工系统：只负责“这个人能干什么”

权限模型：角色 → 权限集合（资源:动作）
    staff_l1  商品读、自己订单读、自己日志读
    staff_l2  + 订单写（退款审核）、全部日志
    admin     + 库存写、系统配置、任意系统调度
"""
import psycopg2

from src.config import pg_dsn

ROLE_PERMS = {
    "staff_l1": {"products:read", "orders:read", "logs:read"},
    "staff_l2": {"products:read", "orders:read", "orders:write", "logs:read", "logs:read_all"},
    "admin":    {"products:read", "products:write", "orders:read", "orders:write",
                 "logs:read", "logs:read_all", "inventory:write", "systems:invoke"},
}

SYSTEM_REQUIRED = {
    "product": "products:read",
    "order": "orders:read",
    "order_write": "orders:write",
    "inventory": "inventory:write",
    "logs": "logs:read",
}


def connect():
    return psycopg2.connect(**pg_dsn(), connect_timeout=5)


def get_role(employee_id: str) -> str | None:
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT role FROM employees WHERE employee_id=%s AND active",
                    (employee_id,))
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def allowed(employee_id: str, system: str) -> bool:
    role = get_role(employee_id)
    need = SYSTEM_REQUIRED.get(system)
    if not role or not need:
        return False
    return need in ROLE_PERMS.get(role, set())


def perms_of(employee_id: str) -> list[str]:
    role = get_role(employee_id)
    return sorted(ROLE_PERMS.get(role, set())) if role else []
