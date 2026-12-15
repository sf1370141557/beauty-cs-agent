# -*- coding: utf-8 -*-
"""05_ask.py —— 结构化查询 → 意图 → 路由 → worker → 审核 → 输出

核心变化：用户的一句话先被解析成 dict（parse_query），后面全用字段，不再靠字符串 in 判断。

记忆分层：
    短期记忆  一次请求内（pq / hits），不落库
    窗口记忆  最近 6 轮问答（SESS[cid]["history"]）
    长期数据  商品在向量库，价格/订单在 PG

流程：
    原始文本 → parse_query() → 域判断 → 红线 → classify() → worker → verify → 输出
"""
import json
import logging
import os
import random
import re
import threading
import time
import uuid
from collections import deque

import chromadb
import psycopg2
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from sentence_transformers import SentenceTransformer

load_dotenv()
logging.basicConfig(filename="app.log", level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s")

# ---------------- 常量 ----------------
DEMOS = {}
BAD = ("裙", "T恤", "衣服", "尺码", "裤", "鞋", "外套")
for ln in open(r"D:\pycharm\monyh01\电商助手\ecom_cs_synthetic\data.jsonl", encoding="utf-8"):
    d = json.loads(ln)
    if any(w in d["user"] + d["bot"] for w in BAD):     # ← 加这两行
        continue
    DEMOS.setdefault(d["scene"], []).append(d)


llm = ChatOpenAI(model="deepseek-chat", temperature=0.3, timeout=15, max_retries=2,
                 api_key=os.getenv("DEEPSEEK_API_KEY"),
                 base_url=os.getenv("DEEPSEEK_BASE_URL"))

MODEL = SentenceTransformer(r"D:\models\bge-base-zh-v1.5")
col = chromadb.PersistentClient("./chroma_shop").get_collection("products")

INTENTS = ["退单", "订单查询", "商品价格", "商品功效", "优惠政策", "闲聊"]
PRIORITY = ["退单", "订单查询", "商品价格", "商品功效", "优惠政策", "闲聊"]

PRODUCT_WORDS = ["化妆水", "爽肤水", "乳液", "霜", "精华", "眼霜", "面膜", "洁面", "卸妆",
                 "口红", "粉底", "防晒", "眼影", "粉饼", "散粉", "沐浴露", "手膜", "套装"]
SERVICE_WORDS = ["退款", "退货", "退换", "退", "订单", "物流", "快递", "发货", "优惠", "活动", "券"]
OUT_DOMAIN = ["鸡腿", "奶茶", "外卖", "饭", "吃", "喝", "衣服", "鞋", "手机", "电脑"]
REDLINE = ["治好", "治愈", "消炎", "替代药", "停药", "处方", "孕妇能用", "哺乳期能用"]

FOLLOW_UP = ["多少钱", "价格", "几块", "哪个好", "区别", "那它", "这个"]
UNSEALED_WORDS = ("没拆", "未拆", "没开封", "未开封", "包装完整")

BRANDS = ["佰草集", "薇姿", "悦诗风吟", "美加净", "蜜丝佛陀", "娇兰"]
CAT2SUB = {"面霜": "面霜类", "化妆水": "化妆水", "洗面奶": "清洁类",
           "眼霜": "眼部护理", "粉底": "底妆类", "口红": "口红类"}
SCENE_MAP = {"商品功效": "商品咨询", "商品价格": "价格", "优惠政策": "价格",
             "退单": "售后", "订单查询": "售后", "闲聊": "咨询"}

RERANK_ON = os.getenv("RERANK", "0") == "1"
rerank = None
if RERANK_ON:
    from sentence_transformers import CrossEncoder
    rerank = CrossEncoder(r".\bge-reranker-v2-m3")

# ---------------- 会话 ----------------
SESS: dict[str, dict] = {}
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def new_state() -> dict:
    return {"history": deque(maxlen=6), "sku": None, "title": None, "last_intent": None}


def _lock(cid: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(cid, threading.Lock())


def connect_pg():
    return psycopg2.connect(host=os.getenv("PGHOST"), port=os.getenv("PGPORT"),
                            dbname=os.getenv("PGDATABASE"), user=os.getenv("PGUSER"),
                            password=os.getenv("PGPASSWORD"), connect_timeout=5)


def safe(fn, pq, state, scene):
    try:
        return fn(pq, state, scene)
    except Exception as e:
        logging.exception(f"worker {getattr(fn, '__name__', fn)} failed: {e}")
        return "这块我暂时查不了，帮您转人工。"


# ---------------- ① 结构化 ----------------
def parse_query(q: str, state: dict) -> dict:
    """把一句话解析成结构化字段；后面所有 worker 只吃这个 dict。"""
    m = re.search(r"\d{6,}", q)
    return {
        "raw": q,
        "intent": None,
        "order_no": m.group(0) if m else "",
        "sku": state.get("sku") or "",
        "product_words": [w for w in PRODUCT_WORDS if w in q],
        "unsealed": any(w in q for w in UNSEALED_WORDS),
        "is_follow_up": any(w in q for w in FOLLOW_UP),
        "in_domain": bool(m) or any(w in q for w in PRODUCT_WORDS)
                     or any(w in q for w in SERVICE_WORDS),
        "out_domain": any(w in q for w in OUT_DOMAIN),
        "redline": any(w in q for w in REDLINE),
        "sub_q": [],
    }


def classify(pq: dict, state: dict) -> list[str]:
    hist = "；".join(x[0] for x in list(state["history"])[-2:]) or "无"
    p = (f"你是电商客服的意图分类器。只能输出一个意图，除非用户一句话问了明确的两件事。\n"
         f"意图（互斥，优先取靠前的）：{INTENTS}\n"
         f"退单＝退款/退货/换货；订单查询＝物流/发货/到哪；"
         f"商品价格＝多少钱；商品功效＝适合什么/什么用/区别；优惠政策＝满减/券。\n"
         f"上一轮商品：{state.get('sku') or '无'}\n最近对话：{hist}\n问题：{pq['raw']}\n"
         f"只输出 JSON 数组，例如 [\"商品功效\"]。")
    try:
        raw = llm.invoke(p).content
        out = json.loads(re.search(r"\[.*\]", raw, re.S).group(0))
        out = [w for w in out if w in INTENTS]
    except Exception:
        out = []
    if not out:                                          # 规则兜底
        if pq["order_no"] or "退" in pq["raw"]:
            out = ["退单"]
        elif ("价" in pq["raw"] or "多少" in pq["raw"]) and not re.search(r"\d+\s*(ml|g)", pq["raw"]):
            out = ["商品价格"]
        elif hist != "无" or pq["is_follow_up"]:
            out = ["商品功效"]
        else:
            out = ["闲聊"]
    return out


def pick(intents: list[str]) -> list[str]:
    for p in PRIORITY:
        if p in intents:
            return [p]
    return intents


# ---------------- ② workers ----------------
def worker_product(pq: dict, state: dict, scene: str) -> str:
    q = pq["raw"]
    query = pq.get("search") or q                     # 检索用拼接文本，字段用原话
    qv = MODEL.encode([query], normalize_embeddings=True).tolist()

    sub = next((v for k, v in CAT2SUB.items() if k in q), None)
    where = {"sub_type": sub} if sub else None
    res = col.query(query_embeddings=qv, n_results=8, where=where)
    if not res["ids"] or not res["ids"][0]:
        return "这个品类我这边没有货，换个品类问？"

    docs, dists, ids = res["documents"][0], res["distances"][0], res["ids"][0]
    if dists[0] > 0.72:
        return "没查到合适的商品，能说个型号或牌子吗？"

    if RERANK_ON and rerank is not None and len(docs) > 1:
        scores = rerank.predict([(query, d) for d in docs])
        order = sorted(range(len(docs)), key=lambda i: -scores[i])[:3]
        docs = [docs[i] for i in order]
        ids = [ids[i] for i in order]

    docs, ids = docs[:3], ids[:3]
    state["sku"] = ids[0]
    state["title"] = docs[0][:30]
    facts = "\n".join(f"- {d}" for d in docs)

    pool = DEMOS.get(SCENE_MAP.get(scene, "")) or DEMOS.get("商品咨询") or []
    picked = random.sample(pool, min(3, len(pool)))
    demos = "\n".join(f"问：{x['user']}\n答：{x['bot']}" for x in picked)
    hist = "\n".join(f"用户：{a}\n客服：{b}" for a, b in state["history"])

    p = (f"你是一个美妆客服参考这些真人客服的说法（别照抄，你不是衣服鞋包的客服）：\n{demos}\n\n"
         f"最近对话（供理解指代）：\n{hist or '无'}\n\n"
         f"只依据商品信息回答，不超过两句，信息里没有就说“页面没标”。\n"
         f"每次回答最后都加一句：“初次使用建议少量点涂，无明显刺激后再正常使用”。\n"
         f"不要说“放心买/保证/绝对”，也不要提配方或“慎用”。\n"
         f"商品信息：\n{facts}\n用户：{q}")
    return llm.invoke(p).content.strip()


def worker_price(pq: dict, state: dict, scene: str = None) -> str:
    qv = MODEL.encode([pq["raw"]], normalize_embeddings=True).tolist()
    brand = next((b for b in BRANDS if b in pq["raw"]), None)

    if brand:                                    # 明确说了品牌 → 先按品牌缩圈
        res = col.query(query_embeddings=qv, n_results=1, where={"brand": brand})
        if res["ids"] and res["ids"][0]:
            state["sku"] = res["ids"][0][0]
            state["title"] = res["documents"][0][0][:30]
        else:                                    # 该品牌没找到 → 不要拿旧商品顶上
            return f"{brand}这边没查到这款，换个款或问人工？"

    sku = state.get("sku")
    if not sku:                                  # 既没品牌也没上下文 → 用原问题检索
        res = col.query(query_embeddings=qv, n_results=1)
        if not res["ids"] or not res["ids"][0]:
            return "您问的是哪一款？说个名字我帮您查价。"
        sku = res["ids"][0][0]
        state["sku"] = sku
        state["title"] = res["documents"][0][0][:30]
    conn = connect_pg()
    cur = conn.cursor()
    try:
        cur.execute("SELECT brand, title, price FROM products WHERE sku = %s", (sku,))
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()
    if not row:
        return "这款价格我这边没查到，帮您转人工。"
    brand, title, price = row
    return (f"{brand} {title[:18]} 单价 {price} 元；两件九折约 {round(float(price) * 1.8, 2)} 元。"
            f"具体以活动页为准。")


def worker_order(pq: dict, state: dict, scene: str = None) -> str:
    if not pq["order_no"]:
        return "麻烦把订单号发我，我帮您查。"
    conn = connect_pg()
    cur = conn.cursor()
    try:
        cur.execute("""SELECT status, tracking_no, sign_time FROM orders
                       WHERE order_no = %s AND user_id = %s""",
                    (pq["order_no"], state.get("uid", "")))
        row = cur.fetchone()
    except Exception:
        row = None
    finally:
        cur.close()
        conn.close()
    if not row:
        return "订单我这边查不到，确认一下订单号，或者帮您转人工。"
    status, tracking, sign_time = row
    tail = f"，物流单号 {tracking}" if tracking else ""
    signed = f"，{sign_time.strftime('%m-%d')} 已签收" if sign_time else ""
    return f"这笔订单现在「{status}」{tail}{signed}。"


def worker_refund(pq: dict, state: dict, scene: str = None) -> str:
    if not pq["order_no"]:
        return "麻烦把订单号发我，我帮您看能不能走 7 天无理由。"
    conn = connect_pg()
    cur = conn.cursor()
    try:
        cur.execute("SELECT sign_time, status FROM orders WHERE order_no = %s AND user_id = %s",
                    (pq["order_no"], state.get("uid", "")))
        row = cur.fetchone()
    except Exception:
        row = None
    finally:
        cur.close()
        conn.close()

    if not row:
        return "这笔订单我这边没查到，帮您转人工核对。"
    sign_time, status = row
    if status != "已签收" or sign_time is None:
        return "这笔订单还没签收，暂时不能申请退货，帮您转人工看看。"

    days = (time.time() - sign_time.timestamp()) / 86400
    if days > 7:
        return f"这笔订单签收已 {int(days)} 天，超过 7 天无理由，帮您转人工处理。"

    if not pq["unsealed"]:
        return ("如果商品还没拆封，可以在订单页点「退货退款」选「7天无理由」，寄回后自动退款；"
                "已经拆封的话不支持无理由退，帮您转人工看看具体情况。")
    return "可以的，签收未满 7 天且未拆封，在订单页点「退货退款」选「7天无理由」即可，寄回后自动退款。"


def worker_policy(pq: dict, state: dict, scene: str = None) -> str:
    return "满 199 减 20；两件九折；不与其他券叠加。具体以商品页活动为准。"


def worker_chat(pq: dict, state: dict, scene: str = None) -> str:
    if any(w in pq["raw"] for w in ("激素", "成分")):
        return "成分表在详情页「全成分」那一栏，您可以看一下；有疑问也可以问人工客服。"
    return "您的问题我不太清楚，需要帮您转接人工客服吗？"


WORKERS = {
    "退单": worker_refund,
    "订单查询": worker_order,
    "商品价格": worker_price,
    "商品功效": worker_product,
    "优惠政策": worker_policy,
    "闲聊": worker_chat,
}


# ---------------- ③ 审核 ----------------
def verify(pq: dict, answers: list[str]) -> bool:
    if not answers:
        return False
    p = (f"用户问题：{pq['raw']}\n回答：{' / '.join(answers)}\n"
         f"这个回答解决了用户的问题吗？只回 是 或 否。")
    try:
        return "是" in llm.invoke(p).content
    except Exception:
        return True


# ---------------- 主流程 ----------------
def ask(q: str, cid: str = "u1") -> str:
    with _lock(cid):
        try:
            return _ask(q, cid)
        except Exception as e:
            logging.exception(f"ask failed: {e}")
            return "系统开小差了，帮您转人工。"


def _ask(q: str, cid: str = "u1") -> str:
    rid = uuid.uuid4().hex[:8]
    t0 = time.time()
    state = SESS.setdefault(cid, new_state())
    state["uid"] = cid                      # 权限用：只查自己的单

    if any(w in q for w in OUT_DOMAIN):
        return "我只负责美妆商品这块，别的帮您转人工。"

    orig = q
    if state.get("title") and any(w in orig for w in FOLLOW_UP):
        search = f"{state['title']} {orig}"       # 只给检索用
    else:
        search = orig

    pq = parse_query(orig, state)
    pq["search"] = search

    if pq["redline"]:
        logging.info(f"[{rid}] cid={cid} q={q} gate=redline")
        return "这个我没法替您判断，帮您转人工。"

    if not pq["in_domain"] and not state.get("sku"):
        return "这个问题我没办法回答您，请问还有别的需要询问的吗？"

    intents = pick(classify(pq, state))
    pq["intent"] = intents[0]
    answers = [safe(WORKERS[it], pq, state, it) for it in intents]

    if not verify(pq, answers) and not any("转人工" in a for a in answers):
        answers.append("这个问题我不太清楚，建议问一下人工客服。")

    state["last_intent"] = intents
    state["history"].append((q, "\n".join(answers)))
    SESS[cid] = state
    logging.info(f"[{rid}] cid={cid} q={q} intent={pq['intent']} order={pq['order_no']} "
                 f"sku={state['sku']} cost={time.time()-t0:.2f}s")
    return "\n".join(answers)


if __name__ == "__main__":
    std = "u1"
    for q in ["适合敏感肌的化妆水有吗",
              "多少钱",
              "订单 202611280001 我要退款，还没拆封",
              "202611200003 退一下",
              "这个能治好痘吗",
              "鸡腿多少钱"]:
        print("Q:", q)
        print("A:", ask(q, std))
        print("-" * 50)
