# -*- coding: utf-8 -*-
"""对比：前缀法（你的思路，修好版） vs 二分答案，随机对拍"""
import random


def by_prefix(a, b):
    """a 升序；b = 可用的土量（已扣车费换算）"""
    n = len(a)
    pre = 0
    for i in range(n):
        pre += a[i]
        avg = (pre + b) // (i + 1)
        if i == n - 1 or avg < a[i + 1]:
            return avg
    return a[0]


def by_binary(a, b):
    lo, hi = min(a), min(a) + b
    ans = lo
    pre = [0]
    for x in sorted(a):
        pre.append(pre[-1] + x)
    import bisect
    s = sorted(a)
    while lo <= hi:
        mid = (lo + hi) // 2
        k = bisect.bisect_right(s, mid)          # 高度 < mid 的个数
        soil = k * mid - pre[k]
        if soil <= b:
            ans, lo = mid, mid + 1
        else:
            hi = mid - 1
    return ans


random.seed(1)
bad = 0
for _ in range(2000):
    n = random.randint(1, 6)
    a = sorted(random.randint(0, 20) for _ in range(n))
    b = random.randint(0, 30)
    x, y = by_prefix(a, b), by_binary(a, b)
    if x != y:
        bad += 1
        if bad <= 5:
            print("不一致:", a, "b=", b, "前缀法=", x, "二分=", y)
print("不一致总数:", bad, "/2000")
