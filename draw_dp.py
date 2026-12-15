# -*- coding: utf-8 -*-
"""画图：滑动窗口 + 单调队列在做什么（REALHW234 示例1 的 k=2 层）"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

# 示例1: times=[2,4,6,3,7], T=10
P = [0, 2, 6, 12, 15, 22]
T = 10
rows = []
for i in range(3, 6):
    xs = [x for x in range(0, i) if P[i] - P[x] <= T]
    rows.append((i, P[i], xs))

fig, ax = plt.subplots(figsize=(11, 6))
n_rows = len(rows)

for r, (i, pi, xs) in enumerate(rows):
    y = n_rows - r
    # 候选 x 格子
    for x in range(0, 5):
        valid = x in xs
        ax.add_patch(Rectangle((x, y - 0.3), 0.9, 0.6,
                               fc="#bbf7d0" if valid else "#f1f5f9",
                               ec="#334155", lw=1))
        ax.text(x + 0.45, y, f"x={x}", ha="center", va="center", fontsize=10,
                color="#065f46" if valid else "#94a3b8")
    ax.text(-0.9, y, f"i={i}\nP={pi}", ha="right", va="center", fontsize=11)
    ax.text(5.2, y, "窗口 = " + (str(xs) if xs else "空"), va="center", fontsize=11, color="#065f46")

ax.text(2.0, n_rows + 1.0, "每一行 = 一个 i；绿色 = 满足 P[i]-P[x] ≤ T 的切点 x",
        ha="center", fontsize=12, weight="bold")
ax.text(2.0, n_rows + 0.5, "窗口只往右移：i=3 是 {1,2} → i=4 是 {2,3} → i=5 是 {3,4}",
        ha="center", fontsize=11, color="#475569")

ax.set_xlim(-2.2, 8.2)
ax.set_ylim(-0.5, n_rows + 1.8)
ax.axis("off")
plt.tight_layout()
plt.savefig("diagram_window.png", dpi=170, bbox_inches="tight", facecolor="white")

# 第二张：单调队列操作
fig2, ax2 = plt.subplots(figsize=(11, 5.5))
steps = [
    ("初始", "[]", "空队列"),
    ("i=3: 新候选 x=2, v=1", "[ (2,1) ]", "还没有可比的，直接进队"),
    ("i=4: 新候选 x=3, v=1", "[ (2,1) (3,1) ]", "1 ≥ 1 → 弹掉旧的? 留着，值相等"),
    ("队列过期检查", "[ (2,1) (3,1) ]", "P[4]-P[2]=9 ≤ 10 → 不过期"),
    ("取最小值", "队首 (2,1) → dp[2][4]=1", "队首就是答案"),
]
ax2.axis("off")
ax2.set_xlim(0, 10)
ax2.set_ylim(-0.5, len(steps) + 0.5)
for i, (title, dq, note) in enumerate(steps):
    y = len(steps) - i
    ax2.text(0.2, y, title, fontsize=12, weight="bold", va="center")
    ax2.text(4.3, y, dq, fontsize=11, color="#1d4ed8", va="center")
    ax2.text(6.9, y, note, fontsize=10, color="#475569", va="center")
ax2.set_title("单调队列：每一步在干什么", fontsize=14, weight="bold")
plt.tight_layout()
plt.savefig("diagram_deque.png", dpi=170, bbox_inches="tight", facecolor="white")
print("已生成 diagram_window.png / diagram_deque.png")
