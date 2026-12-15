import psycopg2,chromadb
from dotenv import load_dotenv
import json
import psycopg2.extras
from sentence_transformers import SentenceTransformer
import os
load_dotenv()

#从PG读
conn = psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                        dbname=os.getenv("PGDATABASE"),
                        user=os.getenv("PGUSER"), password=os.getenv("PGPASSWORD"))

cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
cur.execute("SELECT sku, title,brand,category,sub_type,price,attrs FROM products")
rows=cur.fetchall()

#拼成一句话（检索用的文本）

def doc_text(r):
    a = r["attrs"] or {}
    return (f'{r["brand"]} {r["title"]} 类目:{r["category"]}/{r["sub_type"]} '
            f'价格:{r["price"]} 功效:{",".join(a.get("effect", []))} '
            f'适用:{",".join(a.get("skin", []))} 规格:{a.get("volume", "")}')



#编码入库chroma
model=SentenceTransformer('./bge-base-zh-v1.5')
texts = [doc_text(r) for r in rows]
vecs = model.encode(texts, normalize_embeddings=True, batch_size=32).tolist()   # ← 关键
client=chromadb.PersistentClient('./chroma_shop')
col=client.get_or_create_collection('products')
col.upsert(
    ids=[r['sku'] for r in rows],
    documents=texts,
    embeddings=vecs,
    metadatas=[{'brand':r['brand'],
                'sub_type':r['sub_type'],
                'price':float(r['price']),
                "attrs": json.dumps(r["attrs"] or {}, ensure_ascii=False)} for r in rows],
    )
print('索引完成',col.count())
cur.close()
conn.close()


q='适合敏感肌的化妆水'
qv = model.encode([q], normalize_embeddings=True).tolist()
res=col.query(query_embeddings=qv, n_results=3)
for i,(doc,meta,dist) in enumerate(zip(res['documents'][0],res['metadatas'][0],res['distances'][0])):
    print(i,round(dist,4),meta['brand'],doc[-60:])














