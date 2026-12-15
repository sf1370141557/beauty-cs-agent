import jieba, collections, psycopg2
import os,re,json
from dotenv import load_dotenv
load_dotenv()
conn = psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                        dbname=os.getenv("PGDATABASE"), user=os.getenv("PGUSER"),
                        password=os.getenv("PGPASSWORD"))
cur = conn.cursor()
cur.execute("SELECT title FROM products")
cnt = collections.Counter()
STOP = set("""
官方 旗舰店 正品 专柜 包邮 现货 新款 特惠 活动 赠品 小样 套装 组合
女 男 通用 学生 平价 送礼 网红 爆款 抖音 同款 进口 国货
""".split())
for (t,) in cur.fetchall():
    for w in jieba.cut(t):
        if len(w) >= 2 and w not in STOP:
            cnt[w] += 1
for w, n in cnt.most_common(50):
    print(n, w)
