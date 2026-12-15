# -*- coding: utf-8 -*-
"""REALHW235 小红的花圃抬高方案

思路：二分答案（最终最低高度 H）
  需要土 = Σ max(0, H - h_i)
  花费   = 土量*U + 车数*F，车数 = ceil(土量 / C)
  找最大的 H 使花费 ≤ B
"""
import sys


def main():
    data = sys.stdin.read().split()
    if not data:
        return
    B = int(float(data[0]))
    C = float(data[1])
    F = float(data[2])
    U = float(data[3])
    n = int(data[4])
    hs = [float(x) for x in data[5:5 + n]]

    lo = min(hs)
    hi = lo + B / U + 1          # 上限：所有预算都买土

    def cost(H: float) -> float:
        soil = sum(max(0.0, H - h) for h in hs)
        trucks = -(-soil // C) if C > 0 else 0      # 向上取整
        return soil * U + trucks * F

    # 整数高度二分
    lo_i, hi_i = int(lo), int(hi)
    ans = lo_i
    while lo_i <= hi_i:
        mid = (lo_i + hi_i) // 2
        if cost(mid) <= B:
            ans = mid
            lo_i = mid + 1
        else:
            hi_i = mid - 1
    print(ans)


if __name__ == "__main__":
    main()
