# -*- coding: utf-8 -*-
"""platform/data/clean.py —— 清洗与结构化：切名字 → 抽属性 → 写回 attrs

对应设计图的「清洗 → 切片 → 结构化切片」。
用法：
    python -m platform.data.clean            # 全量重跑
    python -m platform.data.clean --report   # 只统计覆盖率
"""
import json
import os
import re
import sys

import psycopg2

from src.config import pg_dsn

# 品类词：长词优先（“爽肤水”先于“水”）
CATEGORY = sorted([
    "爽肤水", "护肤水", "精华水", "化妆水", "柔肤水", "卸妆水", "卸妆油",
    "洗面奶", "洁面乳", "洁面", "面膜", "眼霜", "面霜", "乳液", "精华液",
    "防晒乳", "粉底液", "粉饼", "散粉", "眼影盘", "眼影", "睫毛膏", "眉笔",
    "口红", "唇膏", "凝露", "磨砂膏", "沐浴露", "手膜", "套装", "霜",
], key=len, reverse=True)

EFFECT = ["补水", "保湿", "控油", "美白", "抗皱", "舒缓", "清洁", "去角质",
          "祛痘", "修复", "滋润", "紧致", "提亮", "淡斑"]
SKIN = ["敏感肌", "干性", "油性", "混合性", "痘痘肌", "孕妇可用", "男士"]
BRANDS = ["佰草集", "薇姿", "悦诗风吟", "美加净", "蜜丝佛陀", "娇兰"]


def split_name_copy(title: str) -> tuple[str | None, str]:
    """按品类词切：第一次命中处为名字结尾（位置优先，同位置取长词）"""
    hits = [(title.find(c), c) for c in CATEGORY if title.find(c) >= 0]
    if not hits:
        return None, title
    pos, word = min(hits, key=lambda x: (x[0], -len(x[1])))
    cut = pos + len(word)
    return title[:cut].strip(), title[cut:].strip()


def volume_of(text: str) -> str:
    m = re.search(r"\d{2,4}\s*(?:ml|g)", text, re.I)
    return m.group(0) if m else ""


def parse(title: str) -> tuple[str | None, dict]:
    name, copy = split_name_copy(title)
    if name is None:
        return None, {"reason": "no_category_word"}
    return name, {
        "name": name,
        "category": next((c for c in CATEGORY if c in name), ""),
        "effect": [w for w in EFFECT if w in copy],
        "skin": [w for w in SKIN if w in copy],
        "volume": volume_of(copy),
        "effect_in_name": [w for w in EFFECT if w in name],
    }


def clean_all(report_only: bool = False) -> dict:
    conn = psycopg2.connect(**pg_dsn())
    cur = conn.cursor()
    cur.execute("SELECT sku, title, attrs FROM products")
    rows = cur.fetchall()

    ok, human = 0, []
    for sku, title, attrs in rows:
        old = attrs or {}
        manual_skin = old.get("skin_source") == "manual"     # 人工补的肤质不动
        name, new = parse(title)
        if name is None:
            human.append({"sku": sku, "title": title})
            continue
        if manual_skin:
            new["skin"] = old.get("skin", [])
            new["skin_source"] = "manual"
        ok += 1
        if not report_only:
            cur.execute("UPDATE products SET attrs=%s WHERE sku=%s",
                        (json.dumps(new, ensure_ascii=False), sku))

    if not report_only:
        conn.commit()

    cur.execute("""
        SELECT count(*) FILTER (WHERE attrs->>'effect' NOT IN ('[]','')),
               count(*) FILTER (WHERE attrs->>'skin'   NOT IN ('[]','')),
               count(*) FILTER (WHERE attrs ? 'volume' AND attrs->>'volume' <> '')
        FROM products
    """)
    eff, skin, vol = cur.fetchone()
    cur.execute("SELECT count(*) FROM products")
    total = cur.fetchone()[0]
    cur.close()
    conn.close()

    result = {"total": total, "parsed": ok, "human": len(human),
              "effect": eff, "skin": skin, "volume": vol}
    print(json.dumps(result, ensure_ascii=False))
    if human:
        with open("human_queue.jsonl", "w", encoding="utf-8") as f:
            for h in human:
                f.write(json.dumps(h, ensure_ascii=False) + "\n")
    return result


if __name__ == "__main__":
    clean_all(report_only="--report" in sys.argv)
