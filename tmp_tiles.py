# -*- coding: utf-8 -*-
"""地砖拾宝：每回合前进 1/2/3 格，≤m 回合恰好到达第 n 块，求最大价值"""
import sys
import time


def solve(n, m, v):
    # v 是 1-indexed 的列表 v[1..n]
    if m * 3 < n:
        return -1
    if m >= n:                       # 每步走 1 格，能捡全部
        return sum(v[1:n + 1])

    NEG = -10 ** 9
    cur = {0: 0}                     # pos -> 最大价值（0 回合）
    for j in range(1, m + 1):
        remain = m - j
        lowest = n - 3 * remain      # 剩下 remain 回合最多走 3*remain 格
        nxt = {}
        for pos, val in cur.items():
            for s in (1, 2, 3):
                np = pos + s
                if np > n:
                    break
                nv = val + v[np]
                if nv > nxt.get(np, NEG):
                    nxt[np] = nv
        # 剪枝：到不了 n 的位置直接丢
        cur = {p: x for p, x in nxt.items() if p >= lowest}
        if not cur:
            return -1
    return cur.get(n, -1)


def main():
    data = sys.stdin.read().split()
    n, m = int(data[0]), int(data[1])
    v = [0] + [int(x) for x in data[2:2 + n]]
    print(solve(n, m, v))


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"[耗时 {time.time()-t0:.2f}s]", file=sys.stderr)
