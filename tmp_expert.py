# -*- coding: utf-8 -*-
"""REALHW233 动态专家路由：每任务分给分数前 K 的专家（都分），负载 < C 才生效"""
import sys


def main():
    data = list(map(int, sys.stdin.read().split()))
    n, e, k, c = data[0], data[1], data[2], data[3]
    vals = data[4:]

    load = [0] * e
    p = 0
    for _ in range(n):
        row = vals[p:p + e]
        p += e
        # 分数降序，同分取编号小
        order = sorted(range(e), key=lambda j: (-row[j], j))[:k]
        for j in order:
            if load[j] < c:
                load[j] += 1

    print(sum(x * x for x in load))
    print(" ".join(map(str, load)))


if __name__ == "__main__":
    main()
