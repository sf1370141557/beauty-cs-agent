# -*- coding: utf-8 -*-
"""购物最大满意度：n ≤ 20 → 枚举所有子集（2^20）"""
import sys
import time


def main():
    data = sys.stdin.read().split()
    p = 0
    budget = int(data[p]); p += 1
    n = int(data[p]); p += 1
    items = []
    for _ in range(n):
        _id, cat, price, sat = map(int, data[p:p + 4]); p += 4
        items.append((cat, price, sat))

    best = 0

    def dfs(i, price, sat, mask, kinds):
        nonlocal best
        if i == n:
            if price > 0:
                k = price // 200
                rate = 30 if kinds >= 3 else 20
                if price - k * rate <= budget and sat > best:
                    best = sat
            return
        dfs(i + 1, price, sat, mask, kinds)
        cat, pr, sa = items[i]
        nk = kinds + (0 if (mask >> cat) & 1 else 1)
        dfs(i + 1, price + pr, sat + sa, mask | (1 << cat), nk)

    dfs(0, 0, 0, 0, 0)
    print(best)


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"[耗时 {time.time()-t0:.2f}s]", file=sys.stderr)
