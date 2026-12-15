# -*- coding: utf-8 -*-
"""mindmap.py —— 用 matplotlib 画知识点树状图（中文，微软雅黑）

用法：python mindmap.py hash
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

CONCEPTS = {
    "hash": {
        "title": "哈希（Hash）",
        "branches": [
            ("本质", ["键 → 桶下标（取模/位运算）", "平均 O(1) 查找与插入"]),
            ("Python 里的形态", ["dict：键值映射", "set：只存键", "两者底层都是哈希表"]),
            ("用途", ["去重：set(列表)", "计数：Counter / d.get(k,0)+1", "缓存：键→值", "判存在：x in d"]),
            ("代价", ["占内存（桶 + 负载因子）", "list/dict 不可哈希，不能当键", "冲突多会退化到 O(n)"]),
            ("易错", ["a is str ≠ 判类型，用 isinstance", "d[k] 缺键会 KeyError，用 get"]),
        ],
    },
    "set": {
        "title": "集合 set",
        "branches": [
            ("是什么", ["无序、不重复", "底层哈希表"]),
            ("操作", ["add / discard / remove", "in 判断 O(1)", "& | - 求交并差"]),
            ("用途", ["去重", "判重", "交并差"]),
            ("坑", ["无序 → 输出要 sorted", "元素必须可哈希"]),
        ],
    },
}


def draw(name: str):
    cfg = CONCEPTS[name]
    branches = cfg["branches"]

    # 逐条分配 y 坐标，保证不重叠
    rows, y = [], 0.0
    for bname, points in branches:
        ys = []
        for _ in points:
            y -= 1.0
            ys.append(y)
        rows.append((bname, points, ys, (ys[0] + ys[-1]) / 2))

    total = abs(y) + 1
    fig, ax = plt.subplots(figsize=(13, max(4, total * 0.55)))
    ax.set_xlim(0, 10)
    ax.set_ylim(y - 0.8, 0.8)
    ax.axis("off")

    def box(x, cy, text, w=2.0, h=0.62, fc="#e0f2fe", fs=11, bold=False):
        ax.add_patch(FancyBboxPatch((x - w / 2, cy - h / 2), w, h,
                                    boxstyle="round,pad=0.05", fc=fc, ec="#334155", lw=1.1))
        ax.text(x, cy, text, ha="center", va="center", fontsize=fs,
                fontweight="bold" if bold else "normal")

    mid = (rows[0][3] + rows[-1][3]) / 2
    box(1.25, mid, cfg["title"], w=2.2, h=0.8, fc="#c7d2fe", fs=13, bold=True)

    for bname, points, ys, cy in rows:
        ax.plot([2.35, 3.15], [mid, cy], color="#64748b", lw=1.2, zorder=1)
        box(4.1, cy, bname, w=2.0, h=0.5, fc="#dbeafe")
        for p, py in zip(points, ys):
            ax.plot([5.1, 6.0], [cy, py], color="#94a3b8", lw=0.7, zorder=1)
            ax.text(6.15, py, "· " + p, ha="left", va="center", fontsize=10.5, color="#0f172a")

    plt.tight_layout()
    out = f"mindmap_{name}.png"
    plt.savefig(out, dpi=170, bbox_inches="tight", facecolor="white")
    print("已生成:", out)


if __name__ == "__main__":
    draw(sys.argv[1] if len(sys.argv) > 1 else "hash")
