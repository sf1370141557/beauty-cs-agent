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

try:
    from src.config import CFG, pg_dsn          # 包内导入
    from src import logging_setup
except ImportError:                              # 直接跑脚本时的兜底
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from src.config import CFG, pg_dsn
    from src import logging_setup

load_dotenv()
logger = logging_setup.setup()

# ---------------- 常量 ----------------
DEMOS = {}
BAD = ("裙", "T恤", "衣服", "尺码", "裤", "鞋", "外套")
for ln in open(CFG["data"]["demo_file"], encoding="utf-8"):
    d = json.loads(ln)
    if any(w in d["user"] + d["bot"] for w in BAD):     # ← 加这两行
        continue
    DEMOS.setdefault(d["scene"], []).append(d)


llm = ChatOpenAI(model=CFG["llm"]["model"], temperature=CFG["llm"]["temperature"],
                 timeout=CFG["llm"]["timeout"], max_retries=CFG["llm"]["max_retries"],
                 api_key=os.getenv("DEEPSEEK_API_KEY"),
                 base_url=os.getenv("DEEPSEEK_BASE_URL"))

import torch as _torch
_DEV = "cuda" if (CFG["models"].get("device") == "auto" and _torch.cuda.is_available()) \
       else (CFG["models"].get("device") if CFG["models"].get("device") != "auto" else "cpu")
MODEL = SentenceTransformer(CFG["models"]["embed"], device=_DEV)

from src.batcher import MicroBatcher

_EMBED_BATCHER = MicroBatcher(
    lambda texts: MODEL.encode(texts, normalize_embeddings=True,
                               batch_size=len(texts), show_progress_bar=False).tolist(),
    max_batch=int(CFG["retrieval"].get("batch_max", 16)),
    window=float(CFG["retrieval"].get("batch_window", 0.02)),
)


def encode_query(text: str) -> list[float]:
    """查询编码走微批处理：并发请求会被合并成一次前向"""
    return _EMBED_BATCHER.submit(text)
col = chromadb.PersistentClient(CFG["data"]["chroma_dir"]).get_collection(CFG["data"]["collection"])

INTENTS = ["退单", "订单查询", "商品价格", "商品功效", "优惠政策", "闲聊"]
PRIORITY = ["退单", "订单查询", "商品价格", "商品功效", "优惠政策", "闲聊"]

PRODUCT_WORDS = ["化妆水", "爽肤水", "乳液", "霜", "精华", "眼霜", "面膜", "洁面", "洗面奶", "卸妆",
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

RERANK_ON = bool(CFG["models"]["rerank_enabled"])
rerank = None
if RERANK_ON:
    from sentence_transformers import CrossEncoder
    rerank = CrossEncoder(CFG["models"]["rerank"], device=_DEV)

# ---------------- 缓存 ----------------
import hashlib as _hash
import time as _time

_ANS_CACHE: dict[str, tuple[float, str]] = {}
_LAST_HITS: dict[str, list] = {}          # cid -> 最近一次命中的片段（给出处用）
CACHE_TTL = 300


def _cache_key(q: str, ctx: str = "") -> str:
    return _hash.md5(f"{ctx}|{q}".encode()).hexdigest()


def cache_get(q: str, ctx: str = "") -> str | None:
    k = _cache_key(q, ctx)
    hit = _ANS_CACHE.get(k)
    if hit and _time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    return None


def cache_put(q: str, ans: str, ctx: str = "") -> None:
    if len(_ANS_CACHE) > 2000:                 # 简单防爆
        _ANS_CACHE.clear()
    _ANS_CACHE[_cache_key(q, ctx)] = (_time.time(), ans)


# ---------------- 会话 ----------------
SESS: dict[str, dict] = {}
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def new_state() -> dict:
    return {"history": deque(maxlen=CFG["agent"]["window_turns"]), "sku": None, "title": None, "last_intent": None}


def _lock(cid: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(cid, threading.Lock())


def connect_pg():
    return psycopg2.connect(**pg_dsn(), connect_timeout=5)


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


RULE_INTENTS = [
    (("退款", "退货", "退一下", "退换"), "退单"),
    (("订单", "物流", "快递", "到哪", "发货"), "订单查询"),
    (("多少钱", "价格", "多贵"), "商品价格"),
    (("优惠", "满减", "券", "活动"), "优惠政策"),
]


def rule_intent(pq: dict) -> list[str]:
    raw = pq["raw"]
    if pq["order_no"] or any(w in raw for w in ("退款", "退货", "退一下", "退换")):
        return ["退单"]
    for words, intent in RULE_INTENTS:
        if any(w in raw for w in words):
            return [intent]
    return []


def classify(pq: dict, state: dict) -> list[str]:
    hit = rule_intent(pq)
    if hit:                                   # 规则能定就不调模型（省 1 次调用）
        return hit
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
    qv = encode_query(query)

    sub = next((v for k, v in CAT2SUB.items() if k in q), None)
    where = {"sub_type": sub} if sub else None
    res = col.query(query_embeddings=qv, n_results=8, where=where)
    if not res["ids"] or not res["ids"][0]:
        return "这个品类我这边没有货，换个品类问？"

    docs, dists, ids = res["documents"][0], res["distances"][0], res["ids"][0]
    if dists[0] > CFG["retrieval"]["distance_threshold"]:
        return "没查到合适的商品，能说个型号或牌子吗？"

    if RERANK_ON and rerank is not None and len(docs) > 1:
        scores = rerank.predict([(query, d) for d in docs])
        order = sorted(range(len(docs)), key=lambda i: -scores[i])[:3]
        docs = [docs[i] for i in order]
        ids = [ids[i] for i in order]

    docs, ids = docs[:3], ids[:3]
    state["sku"] = ids[0]
    state["title"] = docs[0][:30]
    try:
        _LAST_HITS[last_cid[0]] = [
            {"sku": i, "brand": m.get("brand"), "title": d[:40], "distance": round(float(x), 3)}
            for i, m, d, x in zip(ids, res["metadatas"][0], docs, dists)
        ]
    except Exception:
        pass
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
    qv = encode_query(pq["raw"])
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


# ---------------- ②.5 行为拆分 ----------------
INTENT_TOOL = {
    "商品功效": "product_search",
    "商品价格": "price_query",
    "订单查询": "order_query",
    "退单": "refund_check",
    "优惠政策": "policy_query",
    "闲聊": "chat",
}

TOOLS = {
    "product_search": worker_product,
    "price_query": worker_price,
    "order_query": worker_order,
    "refund_check": worker_refund,
    "policy_query": worker_policy,
    "chat": worker_chat,
}

MAX_STEPS = 3


def build_actions(intents: list[str], pq: dict) -> list[dict]:
    """意图 → 可执行动作（工具 + 参数），超过 MAX_STEPS 截断"""
    actions = []
    for it in intents:
        tool = INTENT_TOOL.get(it)
        if not tool:
            actions.append({"tool": None, "intent": it, "error": "no_tool"})
            continue
        actions.append({"tool": tool, "intent": it,
                        "params": {"q": pq["raw"], "order_no": pq["order_no"], "sku": pq["sku"]}})
    return actions[:MAX_STEPS]


def run_actions(actions: list[dict], pq: dict, state: dict) -> tuple[list[str], list[dict]]:
    """执行动作，收集答案与错误分类（undefined_tool / tool_error / step_overflow）"""
    answers, errors = [], []
    for a in actions:
        fn = TOOLS.get(a.get("tool"))
        if fn is None:
            errors.append({"tool": a.get("tool"), "type": "undefined_tool"})
            continue
        try:
            answers.append(fn(pq, state, a["intent"]))
        except Exception as e:                       # noqa: BLE001
            errors.append({"tool": a["tool"], "type": "tool_error", "err": str(e)[:120]})
    return answers, errors


# ---------------- ③ 审核 ----------------
def verify(pq: dict, answers: list[str]) -> bool:
    if not answers:
        return False
    joined = "".join(answers)
    if any(w in joined for w in ("没查到", "没标", "转人工", "未标注")):
        return True                            # 已明确兜底，不用再花一次模型判断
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
    last_cid.set(cid)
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

    ctx0 = state.get("title") or ""          # 用调用前的上下文做键，避免被本轮改写
    cached = cache_get(pq["raw"], ctx0)
    if cached:
        state["history"].append((pq["raw"], cached))
        logging.info(f"[{rid}] cache hit q={pq['raw']}")
        return cached

    intents = pick(classify(pq, state))
    pq["intent"] = intents[0]
    actions = build_actions(intents, pq)
    answers, errors = run_actions(actions, pq, state)

    if not verify(pq, answers) and not any("转人工" in a for a in answers):
        answers.append("这个问题我不太清楚，建议问一下人工客服。")

    state["last_intent"] = intents
    state["history"].append((q, "\n".join(answers)))
    SESS[cid] = state
    cache_put(pq["raw"], "\n".join(answers), ctx0)
    logging.info(f"[{rid}] cid={cid} q={q} intent={pq['intent']} order={pq['order_no']} "
                 f"sku={state['sku']} steps={len(actions)} errors={len(errors)} "
                 f"cost={time.time()-t0:.2f}s")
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


def get_last_hits(cid: str = "u1") -> list:
    """最近一次检索命中的片段（给出处）"""
    return _LAST_HITS.get(cid, [])
