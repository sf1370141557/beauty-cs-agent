# -*- coding: utf-8 -*-
"""gpu_check.py —— 验证 GPU 上编码/重排的速度（在 llm_gpu 环境跑）"""
import time

import torch
from sentence_transformers import SentenceTransformer, CrossEncoder

from src.config import CFG

print("cuda:", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "")

texts = ["适合敏感肌的化妆水"] * 32

for dev in ("cpu", "cuda"):
    if dev == "cuda" and not torch.cuda.is_available():
        continue
    t = time.time()
    m = SentenceTransformer(CFG["models"]["embed"], device=dev)
    load = time.time() - t
    t = time.time()
    m.encode(texts, normalize_embeddings=True, batch_size=32)
    enc = time.time() - t
    print(f"embed {dev}: 加载 {load:.1f}s | 编码 32 条 {enc:.3f}s")

if torch.cuda.is_available():
    t = time.time()
    ce = CrossEncoder(CFG["models"]["rerank"], device="cuda")
    load = time.time() - t
    pairs = [("适合敏感肌的化妆水", f"商品{i}") for i in range(8)]
    t = time.time()
    ce.predict(pairs)
    print(f"rerank cuda: 加载 {load:.1f}s | 8 对 {time.time()-t:.3f}s")
