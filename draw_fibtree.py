# -*- coding: utf-8 -*-
"""画 Fibonacci 树 T5：每个节点左右高度差 ≤ 1，但叶子深度从 2 到 5"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False


class N:
    _id = 0

    def __init__(self, name):
        self.name = name
        self.left = None
        self.right = None
        self.x = 0
        self.y = 0
        self.id = N._id
        N._id += 1


def build(k):
    """T1 = 叶子；Tk = 节点(左 T(k-1), 右 T(k-2))"""
    if k == 1:
        return N("叶")
    node = N(f"T{k}")
    node.left = build(k - 1)
    node.right = build(k - 2) if k - 2 >= 1 else None
    return node


def height(t):
    if not t:
        return 0
    return 1 + max(height(t.left), height(t.right))


def layout(t, depth, x, xs):
    """中序分配 x 坐标"""
    if not t:
        return x
    x = layout(t.left, depth + 1, x, xs)
    t.x = x
    t.y = -depth
    xs.append((t, depth))
    x += 1
    x = layout(t.right, depth + 1, x, xs)
    return x


root = build(5)
xs = []
layout(root, 0, 0, xs)

fig, ax = plt.subplots(figsize=(13, 7))
for t, d in xs:
    for c in (t.left, t.right):
        if c:
            ax.plot([t.x, c.x], [t.y, c.y], color="#334155", lw=1.6, zorder=1)
for t, d in xs:
    leaf = not t.left and not t.right
    color = "#fca5a5" if leaf else "#bfdbfe"
    ax.add_patch(Circle((t.x, t.y), 0.34, fc=color, ec="#334155", lw=1.4, zorder=2))
    label = "叶" if leaf else t.name
    ax.text(t.x, t.y, label, ha="center", va="center", fontsize=9, zorder=3)
    if leaf:
        ax.text(t.x, t.y - 0.62, f"深度{-t.y}", ha="center", va="center",
                fontsize=10, color="#b91c1c")

ax.text(0.5, 1.02, "T5：每个节点左右子树高度差 ≤ 1（平衡），但叶子深度 2~5",
        transform=ax.transAxes, ha="center", fontsize=13, weight="bold")
ax.text(0.5, -0.04, "红色 = 叶子；数字 = 叶子所在深度", transform=ax.transAxes,
        ha="center", fontsize=11, color="#475569")

ax.set_xlim(-1, max(t.x for t, _ in xs) + 1)
ax.set_ylim(-5.2, 0.8)
ax.axis("off")
plt.tight_layout()
plt.savefig("diagram_fibtree.png", dpi=170, bbox_inches="tight", facecolor="white")
print("已生成 diagram_fibtree.png，节点数", len(xs))
