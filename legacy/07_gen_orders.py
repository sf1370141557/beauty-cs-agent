# -*- coding: utf-8 -*-
"""07_gen_orders.py —— 造 40 条订单（覆盖：已签收/未签收/超 7 天/别人家的单）

用法：python 07_gen_orders.py
"""
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

SKUS = ["A19759056799", "A18164178225", "A14113994476", "A538760425353"]

conn = psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                        dbname=os.getenv("PGDATABASE"), user=os.getenv("PGUSER"),
                        password=os.getenv("PGPASSWORD"))
cur = conn.cursor()

SQL = """
INSERT INTO orders (order_no, user_id, sku, qty, amount, status, tracking_no, sign_time)
VALUES (%s, %s, %s, %s, %s, %s, %s, now() - (%s || ' days')::interval)
ON CONFLICT (order_no) DO UPDATE
SET status = EXCLUDED.status, sign_time = EXCLUDED.sign_time
"""

# 40 条：u1 占 30 条，u2 占 10 条
rows = []
for i in range(1, 41):
    uid = "u1" if i <= 30 else "u2"
    order_no = f"2026119{i:05d}"
    sku = SKUS[i % len(SKUS)]
    if i % 5 == 0:                       # 未签收
        status, sign_days, tracking = "已发货", None, f"SF{1000000 + i}"
    elif i % 7 == 0:                     # 已签收但超 7 天
        status, sign_days, tracking = "已签收", 10 + (i % 5), f"SF{1000000 + i}"
    else:                                # 已签收且 7 天内
        status, sign_days, tracking = "已签收", 1 + (i % 5), f"SF{1000000 + i}"
    rows.append((order_no, uid, sku, 1 + i % 3, round(50 + i * 7.5, 2),
                 status, tracking, sign_days))

for r in rows:
    # sign_days 为 None 时不能用 interval 拼接
    if r[-1] is None:
        cur.execute("""
            INSERT INTO orders (order_no, user_id, sku, qty, amount, status, tracking_no, sign_time)
            VALUES (%s,%s,%s,%s,%s,%s,%s,NULL)
            ON CONFLICT (order_no) DO UPDATE
            SET status = EXCLUDED.status, sign_time = NULL
        """, r[:-1])
    else:
        cur.execute(SQL, r)

conn.commit()
cur.execute("SELECT count(*) FROM orders")
print("orders 总数:", cur.fetchone()[0])
cur.execute("SELECT status, count(*) FROM orders GROUP BY status")
print("按状态:", cur.fetchall())
cur.close()
conn.close()
