# -*- coding: utf-8 -*-
"""作用：导出 50 条热销商品让人工填 skin，填完写回 products.attrs。

用法：
    python 03_skin_manual.py export   # 生成 skin_todo.csv
    python 03_skin_manual.py load     # 读 CSV 写回 PG
"""
import csv
import json
import os
import sys

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

CSV_PATH = "skin_todo.csv"
COLUMNS = ["sku", "title", "skin"]          # skin 可多选，用 | 分隔；留空表示未标注


def connect():
    return psycopg2.connect(
        host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
        dbname=os.getenv("PGDATABASE"), user=os.getenv("PGUSER"),
        password=os.getenv("PGPASSWORD"),
    )


def export(n: int = 50):
    conn = connect()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT sku, title
        FROM products
        ORDER BY sales DESC
        LIMIT %s
    """, (n,))
    rows = cur.fetchall()

    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([r["sku"], r["title"], ""])

    print(f"已导出 {len(rows)} 条到 {CSV_PATH}，请填 skin 列（多选用 | 分隔）")
    cur.close()
    conn.close()


def load():
    if not os.path.exists(CSV_PATH):
        print("没有找到", CSV_PATH, "先跑 export")
        return

    conn = connect()
    cur = conn.cursor()
    n = 0
    with open(CSV_PATH, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            skin = [s.strip() for s in (r.get("skin") or "").split("|") if s.strip()]
            if not skin:
                continue
            cur.execute("""
                UPDATE products
                SET attrs = jsonb_set(
                        jsonb_set(coalesce(attrs, '{}'::jsonb), '{skin}', %s::jsonb),
                        '{skin_source}', '"manual"'::jsonb)
                WHERE sku = %s
            """, (json.dumps(skin, ensure_ascii=False), r["sku"]))
            n += 1
    conn.commit()

    cur.execute("""
        SELECT count(*) FROM products
        WHERE attrs->>'skin_source' = 'manual'
          AND attrs->'skin' <> '[]'::jsonb
    """)
    print(f"写回 {n} 条；库里有 skin 的共 {cur.fetchone()[0]} 条")
    cur.close()
    conn.close()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "export"
    if cmd == "export":
        export()
    elif cmd == "load":
        load()
    else:
        print("用法: python 03_skin_manual.py [export|load]")
