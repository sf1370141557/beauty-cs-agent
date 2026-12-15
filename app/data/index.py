# -*- coding: utf-8 -*-
"""platform/data/index.py —— 建向量索引（Chroma）

文本 = 品牌 + 标题 + 类目 + 功效 + 适用肤质 + 规格 + 价格
用法：
    python -m platform.data.index            # 全量重建
    python -m platform.data.index --query "适合敏感肌的化妆水"
"""
import json
import sys

import chromadb
import psycopg2
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

from src.config import CFG, pg_dsn

load_dotenv()


def doc_text(row: dict) -> str:
    a = row["attrs"] or {}
    return (f'{row["brand"]} {row["title"]} 类目:{row["category"]}/{row["sub_type"]} '
            f'价格:{row["price"]} 功效:{",".join(a.get("effect", []))} '
            f'适用:{",".join(a.get("skin", []))} 规格:{a.get("volume", "")}')


def build() -> int:
    conn = psycopg2.connect(**pg_dsn())
    cur = conn.cursor()
    cur.execute("""SELECT sku, title, brand, category, sub_type, price, attrs
                   FROM products""")
    cols = [c.name for c in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    conn.close()

    model = SentenceTransformer(CFG["models"]["embed"])
    texts = [doc_text(r) for r in rows]
    vecs = model.encode(texts, normalize_embeddings=True, batch_size=32).tolist()

    client = chromadb.PersistentClient(CFG["data"]["chroma_dir"])
    col = client.get_or_create_collection(CFG["data"]["collection"])
    col.upsert(
        ids=[r["sku"] for r in rows],
        documents=texts,
        embeddings=vecs,
        metadatas=[{"brand": r["brand"], "sub_type": r["sub_type"],
                    "price": float(r["price"]),
                    "attrs": json.dumps(r["attrs"] or {}, ensure_ascii=False)}
                   for r in rows],
    )
    print(f"索引完成 {col.count()} 条（{len(texts)} 条文本）")
    return col.count()


def query(q: str, k: int = 3):
    model = SentenceTransformer(CFG["models"]["embed"])
    client = chromadb.PersistentClient(CFG["data"]["chroma_dir"])
    col = client.get_collection(CFG["data"]["collection"])
    qv = model.encode([q], normalize_embeddings=True).tolist()
    res = col.query(query_embeddings=qv, n_results=k)
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        print(f"{dist:.3f} | {meta['brand']} | {doc[:50]}")


if __name__ == "__main__":
    if "--query" in sys.argv:
        query(sys.argv[sys.argv.index("--query") + 1])
    else:
        build()
