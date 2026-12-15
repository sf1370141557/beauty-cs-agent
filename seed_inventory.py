# -*- coding: utf-8 -*-
"""seed_inventory.py —— 给前 20 个商品建库存（每个 20 件），跑一次就够"""
import psycopg2

from src.config import pg_dsn

SQL = """
INSERT INTO inventory (sku, color, spec, qty, warehouse)
SELECT p.sku, '默认', '默认', 20, 'main'
FROM products p
WHERE p.sku IS NOT NULL
ON CONFLICT (sku, color, spec, warehouse) DO UPDATE SET qty = EXCLUDED.qty
"""

conn = psycopg2.connect(**pg_dsn())
cur = conn.cursor()
cur.execute(SQL)
conn.commit()
cur.execute("SELECT count(*), coalesce(sum(qty),0) FROM inventory")
rows, qty = cur.fetchone()
print(f"inventory: {rows} 行 / {qty} 件")
cur.close()
conn.close()
