# -*- coding: utf-8 -*-
"""REALHW234 清晰版：三层循环（好懂，n=1000 够用）"""
import sys

INF = float("inf")

data = list(map(int, sys.stdin.read().split()))
n, p, T = data[0], data[1], data[2]
times = data[3:3 + n]
comm = data[3 + n:3 + n + max(0, n - 1)]

if p > n:
    print(-1)
    raise SystemExit

# 前缀和：P[i] = 前 i 层的时间和
P = [0] * (n + 1)
for i in range(1, n + 1):
    P[i] = P[i - 1] + times[i - 1]

# dp[k][i]：前 i 层切成 k 段的最小开销
dp = [[INF] * (n + 1) for _ in range(p + 1)]
dp[0][0] = 0

for k in range(1, p + 1):
    for i in range(k, n + 1):            # 第 k 段结束在 i
        for x in range(k - 1, i):        # 第 k 段 = (x+1 .. i)
            if P[i] - P[x] > T:          # 这一段超时
                continue
            if dp[k - 1][x] == INF:
                continue
            cost = dp[k - 1][x] + (0 if x == 0 else comm[x - 1])
            if cost < dp[k][i]:
                dp[k][i] = cost

print(-1 if dp[p][n] == INF else dp[p][n])
