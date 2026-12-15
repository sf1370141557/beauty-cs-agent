# -*- coding: utf-8 -*-
"""REALHW234 流水线阶段划分（滑窗 + 单调队列，O(p·n)）"""
import sys
from collections import deque

INF = float("inf")


def solve(n, p, T, times, comm):
    if p > n:
        return -1
    P = [0] * (n + 1)
    for i in range(1, n + 1):
        P[i] = P[i - 1] + times[i - 1]

    def cut(x):
        return 0 if x == 0 else comm[x - 1]

    dp_prev = [INF] * (n + 1)
    dp_prev[0] = 0

    for k in range(1, p + 1):
        dp_cur = [INF] * (n + 1)
        dq = deque()
        for i in range(k, n + 1):
            x = i - 1
            if dp_prev[x] < INF:
                v = dp_prev[x] + cut(x)
                while dq and dq[-1][1] >= v:
                    dq.pop()
                dq.append((x, v))
            while dq and P[i] - P[dq[0][0]] > T:
                dq.popleft()
            if dq:
                dp_cur[i] = dq[0][1]
        dp_prev = dp_cur

    return -1 if dp_prev[n] == INF else dp_prev[n]


def main():
    data = list(map(int, sys.stdin.read().split()))
    n, p, T = data[0], data[1], data[2]
    times = data[3:3 + n]
    comm = data[3 + n:3 + n + max(0, n - 1)]
    print(solve(n, p, T, times, comm))


if __name__ == "__main__":
    main()
