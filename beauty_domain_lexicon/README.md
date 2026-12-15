# 美妆·香氛 领域词表与属性 Taxonomy

美妆、护肤、香氛行业的领域词典、功效维度与感官属性 taxonomy，开源可复用。
适用于 aspect 抽取、属性打标、语义搜索、商品画像等任务，可作为标签空间 / few-shot 样例 / 评测 gold set。

## 目录结构

```
dict/          领域词典（新词发现产出）
efficacy/      功效维度 taxonomy（每品类 366 维）
attributes/    品类·功效·感官属性 中英映射
```

## 各文件说明

### dict/
- `vocabulary.txt` (271KB) — 领域词典
- `vocabulary_word.txt` (3.7MB) — 带词频/权重的领域词典

### efficacy/ （功效 taxonomy）
- `feature_names_mianbujinghua.json` — 面部精华，366 个功效维度
- `feature_names_mianshuang.json` — 面霜，366 个功效维度
- `feature_names_shentiru.json` — 身体乳，366 个功效维度

维度名形如 `effect_祛黑眼圈`、`effect_抗初老`、`effect_保湿补水`，是细粒度功效标签的完整枚举。

### attributes/
- `other_attributes.json` — 品类（pinlei：面霜/精华/身体乳）+ 功效大类（effect：修护/美白/抗老/维稳/祛痘/抗氧化…）+ 上市状态（launched）中英映射
- `qda_headers.json` (67 行) — QDA 定量描述分析感官属性 schema，含：
  - 香调（Pre-use Fragrance）：Floral 花香 / Fougere 馥奇 / Fruity 果香 / Oriental 东方调 / Citrus 柑橘
  - 使用前外观、指尖触感、使用中肤感、使用后肤感/外观（即时与 5 分钟）
  - 仪器测量项（Instrumental：色度等）
  - 每属性含 中英名 + 评分基准 + 拼接属性名

## 来源

- dict/ ← 新词发现任务产出（2022）
- efficacy/、attributes/ ← 功效预测模型项目的特征与属性 schema（2022）
