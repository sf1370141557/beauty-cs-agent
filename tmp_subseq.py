# -*- coding: utf-8 -*-
"""目标串补全：答案 = len(T) - LCS(T, S)"""
import sys
import time


def solve(T, S):
    # LCS 滚动数组
    prev = [0] * (len(S) + 1)
    for i in range(1, len(T) + 1):
        cur = [0] * (len(S) + 1)
        ti = T[i - 1]
        for j in range(1, len(S) + 1):
            if ti == S[j - 1]:
                cur[j] = prev[j - 1] + 1
            else:
                cur[j] = cur[j - 1] if cur[j - 1] > prev[j] else prev[j]
        prev = cur
    return len(T) - prev[-1]


if __name__ == "__main__":
    data = sys.stdin.read().split()
    T, S = data[0], data[1]
    t0 = time.time()
    print(solve(T, S))
    print(f"[耗时 {time.time()-t0:.2f}s]", file=sys.stderr)
