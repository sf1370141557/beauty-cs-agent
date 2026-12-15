# -*- coding: utf-8 -*-
"""bench.py —— 并发压测：测 /ask 的 P50/P95/P99、错误率、吞吐

用法：
    python bench.py                # 默认：10 并发 × 20 轮，两种模式各跑一次
    python bench.py --n 20 --rounds 10
"""
import argparse
import asyncio
import statistics
import time

import aiohttp

URL = "http://127.0.0.1:8000/ask"
QUESTIONS = [
    "适合敏感肌的化妆水有吗", "控油洗面奶推荐", "保湿面霜有哪些",
    "有没有男士用的", "薇姿的精华什么功效", "娇兰最贵的多少钱",
    "敏感肌能用这个吗", "干皮用什么", "清爽型的水有哪些",
]


async def _one(session, i, same_user: bool, mixed: bool = False):
    uid = "u1" if same_user else f"u{i}"
    t0 = time.time()
    try:
        q = QUESTIONS[(i + int(time.time())) % len(QUESTIONS)] if mixed else QUESTIONS[0]
        async with session.post(URL, json={"q": q, "user_id": uid}, timeout=60) as r:
            await r.read()
            return time.time() - t0, r.status
    except Exception as e:                                   # noqa: BLE001
        return time.time() - t0, f"ERR:{type(e).__name__}"


async def run(n: int, rounds: int, same_user: bool, label: str, mixed: bool = False):
    lat, codes = [], []
    async with aiohttp.ClientSession() as s:
        for _ in range(rounds):
            res = await asyncio.gather(*[_one(s, i, same_user, mixed) for i in range(n)])
            lat += [t for t, _ in res]
            codes += [c for _, c in res]

    lat.sort()
    ok = sum(1 for c in codes if c == 200)
    p = lambda q: lat[max(0, int(len(lat) * q) - 1)]
    total_time = sum(lat) / max(1, n)                       # 粗略墙钟
    print(f"\n【{label}】并发 {n} × {rounds} 轮 = {len(lat)} 次")
    print(f"  成功 {ok}/{len(lat)}  错误率 {1 - ok / len(lat):.1%}")
    print(f"  P50 {p(.5):.2f}s   P95 {p(.95):.2f}s   P99 {p(.99):.2f}s   最大 {lat[-1]:.2f}s")
    print(f"  平均 {statistics.mean(lat):.2f}s   吞吐约 {len(lat) / max(total_time, 0.01):.2f} req/s（单请求耗时口径）")
    return {"label": label, "n": n, "ok": ok, "total": len(lat),
            "p50": round(p(.5), 2), "p95": round(p(.95), 2), "p99": round(p(.99), 2)}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--rounds", type=int, default=20)
    args = ap.parse_args()

    r1 = await run(args.n, args.rounds, True, "同一会话（应排队）")
    r2 = await run(args.n, args.rounds, False, "不同会话（应并行）")
    r3 = await run(args.n, args.rounds, False, "不同问题（缓存不命中）", mixed=True)
    print("\n对比：同会话 P95 %.2fs vs 不同会话 P95 %.2fs" % (r1["p95"], r2["p95"]))


if __name__ == "__main__":
    asyncio.run(main())
