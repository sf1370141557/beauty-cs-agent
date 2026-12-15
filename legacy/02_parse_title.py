import os,re,json
import psycopg2
from dotenv import load_dotenv

load_dotenv()

CATEGORY = sorted([
    "爽肤水","护肤水","精华水","化妆水","柔肤水","卸妆水","卸妆油","爽肤喷雾",'粉饼','粉底液','卸妆液','眼影盘','眼影',
    "睫毛膏","睫毛液","眉笔","眉粉","眉膏","眼线笔","眼线液","眼线膏",'手膜',
    "洗面奶","洁面乳","洁面","面膜","眼霜","面霜","乳液","精华液","防晒乳","粉底液","口红","唇膏",'凝露','磨砂膏','海绵',
    '套装','泡沫','鼻贴','磨砂','沐浴露','散粉','粉扑',"霜","乳",
], key=len, reverse=True)

import json, glob
EFFECT = set()
for f in glob.glob(r".\beauty_domain_lexicon\efficacy\*.json"):
    for w in json.load(open(f, encoding="utf-8")):
        EFFECT.add(w.replace("effect_", ""))
EFFECT=list(EFFECT)
for i in ["补水","保湿","控油","美白","抗皱","舒缓","清洁","去角质","祛痘","修复","滋润","紧致"]:
    EFFECT.append(i)
SKIN   = ["敏感肌","干性","油性","混合性","痘痘肌","孕妇可用","男士"]

def split_name_copy(title:str):
    for c in CATEGORY:
        i=title.find(c)      #下标
        if i>=0 and len(c)>=1:
            cut=i+len(c)
            return title[:cut].strip(),title[cut:].strip()
    return None,title

def extract_effect_copy(copy:str):
    m = re.search(r'\d{2,4}\s*(?:ml|mg|g)', copy, re.I)
    return {
        'effect':[w for w in EFFECT if w in copy],
        'skin':[w for w in SKIN if w in copy],
        'volume':m.group(0) if m else '',
    }

def parse(title):
    title, copy = split_name_copy(title)
    if not title:
        return None,'reason:没找到'
    else:
        attrs=extract_effect_copy(copy)
        attrs['name']=title
        attrs['effect_in_name']=[w for w in EFFECT if w in title]
        attrs["category"] = next((c for c in CATEGORY if c in title), "")
    return title, attrs
conn = psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                        dbname=os.getenv("PGDATABASE"), user=os.getenv("PGUSER"),
                        password=os.getenv("PGPASSWORD"))
cur = conn.cursor()
cur.execute('SELECT sku, title FROM products')
ok,human=0,0
human_mes=[]
for sku,title in cur.fetchall():
    name,attrs = parse(title)
    if name is None:
        human_mes.append({'sku':sku,'title':title})
        human+=1
        continue
    ok+=1
    cur.execute("UPDATE products SET attrs=%s WHERE sku=%s",
                (json.dumps(attrs, ensure_ascii=False), sku))
cur.execute("SELECT sku, title FROM products LIMIT 15")
row=cur.fetchall()
for sku, title in row[:10]:
    name, attrs = parse(title)
    if name is None:
        print("认不出 |", title[:40], "|", attrs)  # attrs 是那句 reason
    else:
        print(repr(name), "||", attrs.get("category"), "||", title[:40])
conn.commit()
with open("human_queue.jsonl", "w", encoding="utf-8") as f:
    for h in human_mes:
        f.write(json.dumps(h, ensure_ascii=False) + "\n")

print("解析成功 %d 条，人工队列 %d 条" % (ok, len(human_mes)))

cur.close(); conn.close()










