# -*- coding: utf-8 -*-
"""03_ask.py —— 意图 → 路由 → 子 agent → 审核 → 输出（带多轮指代）

流程：
    用户输入 → ①意图(可多个, 带上一轮状态) → ②路由 → ③worker → ④审核 → 输出
"""
import json
import os
import time
import uuid
import logging

import chromadb
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from sentence_transformers import SentenceTransformer

load_dotenv()
logging.basicConfig(filename="app.log", level=logging.INFO,
                    format="%(asctime)s | %(levelname)s | %(message)s")

llm = ChatOpenAI(model="deepseek-chat", temperature=0.3,
                 api_key=os.getenv("DEEPSEEK_API_KEY"),
                 base_url=os.getenv("DEEPSEEK_BASE_URL"))

MODEL = SentenceTransformer(r"D:\models\bge-base-zh-v1.5")
col = chromadb.PersistentClient("./chroma_shop").get_collection("products")

INTENTS = ["商品功效", "订单查询", "优惠政策", "退单", "闲聊"]
REDLINE = ["治好", "保证不过敏", "最低价", "给我退了", "替代药", "孕妇能用", "老板电话"]

SESS: dict[str, dict] = {}          # 会话状态：cid -> {sku, brand, last_intent}


# ---------- ① 意图 ----------
def classify(q: str, state: dict) -> list[str]:
    p = (f"从 {INTENTS} 中选出所有符合的，逗号分隔，只输出词。\n"
         f"上一轮商品：{state.get('sku') or '无'}\n问题：{q}")
    raw = llm.invoke(p).content
    out = [w.strip() for w in raw.replace("，", ",").split(",")]
    return [w for w in out if w in INTENTS] or ["闲聊"]


# ---------- ③ workers ----------
def worker_product(q: str, state: dict) -> str:
    query = q if state.get("sku") else f"{state.get('sku', '')} {q}"
    qv = MODEL.encode([query], normalize_embeddings=True).tolist()
    res = col.query(query_embeddings=qv, n_results=3)
    docs, metas, dists = res["documents"][0], res["metadatas"][0], res["distances"][0]

    if dists and dists[0] > 0.75:                     # 置信不够
        return "没查到合适的商品，能说个型号或牌子吗？"

    facts = "\n".join(f"- {d}" for d in docs)
    state["sku"] = docs[0][:30]
    p = ("你是这家美妆店的客服，说话短、实在，别用“亲/呢/哦”。\n"
         "只依据下面信息回答；信息里没有就说“页面没标”，不要猜。不超过两句。\n"
         f"信息：\n{facts}\n用户：{q}")
    return llm.invoke(p).content.strip()


def worker_order(q: str, state: dict) -> str:
    """订单：暂时用固定表（后面接真订单表/接口）"""
    return "订单这块我这边查不到，帮您转人工核对一下。"


def worker_policy(q: str, state: dict) -> str:
    POLICY = ("满 199 减 20；两件九折；不与其他券叠加。"
              "具体以商品页活动为准")
    return POLICY


def worker_refund(q: str, state: dict) -> str:
    return "退换要看商品状态和时效，我这边不判，帮您转人工处理。"


WORKERS = {
    "商品功效": worker_product,
    "订单查询": worker_order,
    "优惠政策": worker_policy,
    "退单": worker_refund,
    "闲聊": lambda q, s: "我主要帮您看商品和订单，别的问题可以问人工客服。",
}


# ---------- ④ 审核 ----------
def verify(q: str, answers: list[str]) -> bool:
    if not answers:
        return False
    p = (f"用户问题：{q}\n回答：{' / '.join(answers)}\n"
         f"这个回答解决了用户的问题吗？只回 是 或 否。")
    return "是" in llm.invoke(p).content


# ---------- 主流程 ----------
def ask(q: str, cid: str = "u1") -> str:
    rid = uuid.uuid4().hex[:8]
    t0 = time.time()
    state = SESS.setdefault(cid, {"sku": None, "brand": None, "last_intent": None})

    if any(w in q for w in REDLINE):                    # 红线：直接转人工
        logging.info(f"[{rid}] cid={cid} q={q} gate=redline")
        return "这个我没法替您判断，帮您转人工。"

    intents = classify(q, state)                        # ①
    answers = []
    for it in intents:                                  # ②③
        answers.append(WORKERS[it](q, state))

    ok = verify(q, answers)                             # ④
    if not ok:
        answers.append("这个问题我拿不准，建议问一下人工客服。")

    state["last_intent"] = intents
    SESS[cid] = state
    logging.info(f"[{rid}] cid={cid} q={q} intents={intents} ok={ok} "
                 f"cost={time.time()-t0:.2f}s")
    return "\n".join(answers)


if __name__ == "__main__":
    std = "u1"
    for q in ["适合敏感肌的化妆水有吗",
              "多少钱",
              "这个能治好痘吗",
              "那它和佰草集平衡水有啥区别"]:
        print("Q:", q)
        print("A:", ask(q, std))
        print("-" * 50)
