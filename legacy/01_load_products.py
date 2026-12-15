'''
id-信息-商品
数据集入库-库向量化-rag
用户-id-商品-信息结合-rag检索-返回输出

'''
import pandas as pd
import psycopg2
from dotenv import load_dotenv
import os
load_dotenv()
conn = psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                        dbname=os.getenv("PGDATABASE"),
                        user=os.getenv("PGUSER"), password=os.getenv("PGPASSWORD"))
cur=conn.cursor()

df=pd.read_csv('主播商品池.csv')
df = df.sort_values("update_time").drop_duplicates("id", keep="last")
for _,r in df.iterrows():
    cur.execute('''
    INSERT INTO products (sku,title,brand,category,sub_type,price,
                          sales,comments,male_only,amount)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    ON CONFLICT (sku) DO UPDATE SET
      title=EXCLUDED.title,price=EXCLUDED.price,
      sales=EXCLUDED.sales,amount=EXCLUDED.amount
    ''',(r['id'],r['title'],r['店名'],r['main_type'],r['sub_type'],float(r['price']),
         int(r['sale_count']),int(r['comment_count']),str(r['是否为男士专用'])=='是',float(r['销售额'])))
conn.commit()
cur.execute('SELECT count(*) FROM products')
print('入库',cur.fetchone()[0],'条')
cur.close();conn.close()













































