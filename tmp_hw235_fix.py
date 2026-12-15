# -*- coding: utf-8 -*-
"""REALHW235 修好版：精确算最大土量 + 前缀法"""
import sys


def max_soil(B, C, F, U):
    """在预算 B 内最多能运多少单位土（含每辆车 F 的运费）"""
    lo, hi = 0, int(B / U) + 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        trucks = (mid + C - 1) // C
        if mid * U + trucks * F <= B:
            lo = mid
        else:
            hi = mid - 1
    return lo


def solve(B, C, F, U, hs):
    hs = sorted(hs)
    b = max_soil(B, C, F, U)
    n = len(hs)
    pre = 0
    for i in range(n):
        pre += hs[i]
        avg = (pre + b) // (i + 1)
        if i == n - 1 or avg < hs[i + 1]:
            return avg
    return hs[0]


if __name__ == "__main__":
    data = sys.stdin.read().split()
    B, C, F, U = float(data[0]), float(data[1]), float(data[2]), float(data[3])
    n = int(data[4])
    hs = [float(x) for x in data[5:5 + n]]
    print(int(solve(B, C, F, U, hs)))
