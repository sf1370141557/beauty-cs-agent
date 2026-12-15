# -*- coding: utf-8 -*-
"""地砖拾宝 v2：列表 DP + 窗口裁剪（更快）"""
import sys
import time


def solve(n, m, v):
    if m * 3 < n:
        return -1
    if m >= n:
        return sum(v[1:n + 1])

    NEG = -1
    dp = [NEG] * (n + 4)
    dp[0] = 0
    for j in range(1, m + 1):
        remain = m - j
        low = n - 3 * remain            # 再小了来不及
        high = min(3 * j, n)            # 再大了走不到
        ndp = [NEG] * (n + 4)
        lo_prev = max(0, low - 3)
        hi_prev = min(n, high)
        for p in range(lo_prev, hi_prev + 1):
            base = dp[p]
            if base < 0:
                continue
            for s in (1, 2, 3):
                q = p + s
                if q > high:
                    break
                nv = base + v[q]
                if nv > ndp[q]:
                    ndp[q] = nv
        dp = ndp
        if high < low:
            return -1
    return dp[n] if dp[n] >= 0 else -1


def main():
    data = sys.stdin.read().split()
    n, m = int(data[0]), int(data[1])
    v = [0] + [int(x) for x in data[2:2 + n]]
    print(solve(n, m, v))


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"[耗时 {time.time()-t0:.2f}s]", file=sys.stderr)
