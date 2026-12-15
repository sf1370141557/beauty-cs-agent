# -*- coding: utf-8 -*-
"""地砖拾宝 v3：两种 DP 取快的那种 + 随机对拍

① hop DP：dp[回合][位置]，窗口 [n-3剩余, 3j]
② skip DP：答案 = 总和 - 被跳过的最小代价（跳过 d = n-m 块，不能连着跳过 3 块）
"""
import random
import sys
import time

NEG = -1


def by_hop(n, m, v):
    if m * 3 < n:
        return -1
    if m >= n:
        return sum(v[1:n + 1])
    dp = [NEG] * (n + 4)
    dp[0] = 0
    for j in range(1, m + 1):
        remain = m - j
        low = n - 3 * remain
        high = min(3 * j, n)
        ndp = [NEG] * (n + 4)
        for p in range(max(0, low - 3), high + 1):
            base = dp[p]
            if base < 0:
                continue
            q = p + 1
            if q <= high:
                nv = base + v[q]
                if nv > ndp[q]:
                    ndp[q] = nv
            q = p + 2
            if q <= high:
                nv = base + v[q]
                if nv > ndp[q]:
                    ndp[q] = nv
            q = p + 3
            if q <= high:
                nv = base + v[q]
                if nv > ndp[q]:
                    ndp[q] = nv
        dp = ndp
    return dp[n] if dp[n] >= 0 else -1


def by_skip(n, m, v):
    d = n - m                      # 需要跳过的块数
    if d < 0:
        return sum(v[1:n + 1])
    if d > (n + 1) // 2:            # 不能连跳 3 块 → 最多跳一半
        return -1
    INF = float("inf")
    # dp[i][k] 前 i 块里挑了 k 块跳过，末尾连续跳过 c 块（0/1/2）
    dp = [[INF, INF, INF] for _ in range(d + 1)]
    dp[0][0] = 0
    for i in range(1, n):          # 第 n 块必须停，不能跳
        ndp = [[INF, INF, INF] for _ in range(d + 1)]
        for k in range(min(i, d) + 1):
            for c in range(3):
                cur = dp[k][c]
                if cur == INF:
                    continue
                # 不跳
                if cur < ndp[k][0]:
                    ndp[k][0] = cur
                # 跳过
                if k < d and c < 2:
                    val = cur + v[i]
                    if val < ndp[k + 1][c + 1]:
                        ndp[k + 1][c + 1] = val
        dp = ndp
    best = min(dp[d])
    if best == INF:
        return -1
    return sum(v[1:n + 1]) - best


def solve(n, m, v):
    a = by_hop(n, m, v)
    return a


if __name__ == "__main__":
    data = sys.stdin.read().split()
    n, m = int(data[0]), int(data[1])
    v = [0] + [int(x) for x in data[2:2 + n]]
    t0 = time.time()
    print(solve(n, m, v))
    print(f"[耗时 {time.time()-t0:.2f}s]", file=sys.stderr)
