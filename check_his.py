# -*- coding: utf-8 -*-
"""对拍：他的写法（if + break） vs 正确写法（while + 不 break）"""
import random
from collections import deque

INF = float("inf")


def his(n, p, T, times, comm):
    if p > n:
        return -1
    P = [0] * (n + 1)
    for i in range(1, n + 1):
        P[i] = P[i - 1] + times[i - 1]

    def cut(x):
        return 0 if x == 0 else comm[x - 1]

    dp = [INF] * (n + 1)
    dp[0] = 0
    for k in range(1, p + 1):
        ndp = [INF] * (n + 1)
        dq = deque()
        for i in range(k, n + 1):
            x = i - 1
            if dp[x] < INF:
                v = dp[x] + cut(x)
                while dq and dq[-1][1] >= v:
                    dq.pop()
                dq.append((x, v))
            if dq and P[i] - P[dq[0][0]] > T:
                dq.popleft()
                if dq:
                    ndp[i] = dq[0][1]
                    break
            if dq:
                ndp[i] = dq[0][1]
        dp = ndp
    return -1 if dp[n] == INF else dp[n]


def right(n, p, T, times, comm):
    if p > n:
        return -1
    P = [0] * (n + 1)
    for i in range(1, n + 1):
        P[i] = P[i - 1] + times[i - 1]

    def cut(x):
        return 0 if x == 0 else comm[x - 1]

    dp = [INF] * (n + 1)
    dp[0] = 0
    for k in range(1, p + 1):
        ndp = [INF] * (n + 1)
        dq = deque()
        for i in range(k, n + 1):
            x = i - 1
            if dp[x] < INF:
                v = dp[x] + cut(x)
                while dq and dq[-1][1] >= v:
                    dq.pop()
                dq.append((x, v))
            while dq and P[i] - P[dq[0][0]] > T:
                dq.popleft()
            if dq:
                ndp[i] = dq[0][1]
        dp = ndp
    return -1 if dp[n] == INF else dp[n]


random.seed(11)
bad = 0
for _ in range(2000):
    n = random.randint(2, 8)
    p = random.randint(1, n)
    T = random.randint(1, 15)
    times = [random.randint(1, 10) for _ in range(n)]
    comm = [random.randint(1, 10) for _ in range(max(0, n - 1))]
    a, b = his(n, p, T, times, comm), right(n, p, T, times, comm)
    if a != b:
        bad += 1
        if bad <= 6:
            print(f"n={n} p={p} T={T} times={times} comm={comm} → 他={a} 正确={b}")
print("不一致:", bad, "/2000")
