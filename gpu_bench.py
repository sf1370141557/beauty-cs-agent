# -*- coding: utf-8 -*-
"""gpu_bench.py —— 预热后的真实对比（CPU vs GPU，编码 + 重排）"""
import time

import torch
from sentence_transformers import SentenceTransformer, CrossEncoder

from src.config import CFG

MODEL = CFG["models"]["embed"]
RERANK = CFG["models"]["rerank"]
texts = [f"美妆商品标题 {i} 补水保湿控油" for i in range(64)]


def bench_embed(dev: str, batch: int = 32):
    m = SentenceTransformer(MODEL, device=dev)
    m.encode(texts[:2], normalize_embeddings=True, batch_size=batch)      # 预热
    t = time.time()
    m.encode(texts, normalize_embeddings=True, batch_size=batch, show_progress_bar=False)
    return time.time() - t


def bench_rerank(dev: str, n: int = 8, warm=True):
    ce = CrossEncoder(RERANK, device=dev)
    pairs = [("适合敏感肌的化妆水", t) for t in texts[:n]]
    if warm:
        ce.predict(pairs[:2])
    t = time.time()
    ce.predict(pairs)
    return time.time() - t


for dev in ("cpu", "cuda"):
    if dev == "cuda" and not torch.cuda.is_available():
        continue
    e = bench_embed(dev)
    r = bench_rerank(dev)
    print(f"{dev}: 编码 64 条 {e:.3f}s | 重排 8 对 {r:.3f}s")
