# -*- coding: utf-8 -*-
"""满减购物：DP（按 总价 × 是否已有3个类别），比 2^n 枚举更稳"""
import sys


def main():
    data = list(map(int, sys.stdin.read().split()))
    budget = data[0]
    n = data[1]
    items = []
    p = 2
    for _ in range(n):
        _id, cat, price, sat = data[p:p + 4]
        p += 4
        items.append((cat, price, sat))

    MAXP = sum(x[1] for x in items) + 1
    # dp[k][price] = 最大满意度；k = 已含不同类别数（0,1,2,3+ 都记 3）
    NEG = -1
    dp = [[NEG] * MAXP for _ in range(4)]
    dp[0][0] = 0

    for cat, price, sat in items:
        ndp = [row[:] for row in dp]           # 不买
        for k in range(4):
            nk = min(3, k + 1) if True else k  # 先占位，下面按类别去重
            for pr in range(MAXP - price):
                if dp[k][pr] < 0:
                    continue
                # 这里无法知道“这个类别是否已选过”，所以改用位掩码版本
        dp = ndp

    # 上面的写法不够，改用一个集合记录类别 → 用 DP 字典：(price, mask) 不现实
    # 改为：dp[price][catmask中“是否已含3类”] 但要判重，需要记录具体类别
    # 类别 ≤ 10，用状态 = (price, 已选类别集合) 太大
    # 结论：n ≤ 20 时，直接枚举 2^n 更简单，见 tmp_shop.py
    print(-1)


if __name__ == "__main__":
    main()
