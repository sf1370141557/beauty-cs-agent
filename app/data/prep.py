# -*- coding: utf-8 -*-
"""platform/data/prep.py —— 数据准备：把 CSV / Excel 统一成商品行，写进 PostgreSQL

对应设计图的「数据准备 → 统一 json → 入库」。
用法：
    python -m platform.data.prep 主播商品池.csv
"""
import sys

import pandas as pd
import psycopg2

from src.config import pg_dsn

# CSV 列名 → 库字段（不同来源在这里映射，别散在代码里）
COLUMN_MAP = {
    "id": "sku", "title": "title", "店名": "brand",
    "main_type": "category", "sub_type": "sub_type",
    "price": "price", "sale_count": "sales", "comment_count": "comments",
    "是否为男士专用": "male_only", "销售额": "amount",
}

UPSERT = """
INSERT INTO products (sku, title, brand, category, sub_type, price,
                      sales, comments, male_only, amount)
VALUES (%(sku)s, %(title)s, %(brand)s, %(category)s, %(sub_type)s,
        %(price)s, %(sales)s, %(comments)s, %(male_only)s, %(amount)s)
ON CONFLICT (sku) DO UPDATE SET
  title = EXCLUDED.title, price = EXCLUDED.price,
  sales = EXCLUDED.sales, comments = EXCLUDED.comments,
  amount = EXCLUDED.amount
"""


def read_rows(path: str) -> list[dict]:
    """读文件 → 统一成 dict 列表"""
    if path.lower().endswith((".xls", ".xlsx")):
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path, encoding="utf-8-sig")

    df = df.rename(columns=COLUMN_MAP)
    need = {"sku", "title", "price"}
    if not need.issubset(df.columns):
        raise ValueError(f"缺列：{need - set(df.columns)}")

    df = df.dropna(subset=["title", "price"])
    df["male_only"] = df.get("male_only", False).astype(str).isin(["是", "True", "1"])

    rows = []
    for _, r in df.iterrows():
        rows.append({
            "sku": str(r["sku"]), "title": str(r["title"]),
            "brand": str(r.get("brand", "") or ""),
            "category": str(r.get("category", "") or ""),
            "sub_type": str(r.get("sub_type", "") or ""),
            "price": float(r["price"]),
            "sales": int(r.get("sales", 0) or 0),
            "comments": int(r.get("comments", 0) or 0),
            "male_only": bool(r["male_only"]),
            "amount": float(r.get("amount", 0) or 0),
        })
    return rows


def ingest(path: str) -> int:
    rows = read_rows(path)
    conn = psycopg2.connect(**pg_dsn())
    cur = conn.cursor()
    for r in rows:
        cur.execute(UPSERT, r)
    conn.commit()
    cur.execute("SELECT count(*) FROM products")
    total = cur.fetchone()[0]
    cur.close()
    conn.close()
    print(f"读入 {len(rows)} 行，库内 {total} 条")
    return total


if __name__ == "__main__":
    ingest(sys.argv[1] if len(sys.argv) > 1 else "主播商品池.csv")
