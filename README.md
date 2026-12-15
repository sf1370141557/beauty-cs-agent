# 电商客服 AI 助手（美妆直播代运营）

面向美妆直播团队的商品问答与售后助手：回答商品参数/功效、查价、查订单、判 7 天无理由，
答不了就转人工。**数据为公开商品样本 + 模拟订单，非真实客户数据。**

---

## 一、它解决什么问题

| 需求 | 做法 |
|---|---|
| 粉丝问“适合敏感肌吗/有什么区别” | 商品属性检索 + few-shot 语气 |
| “多少钱” | 查 PG 价格（不靠模型编） |
| “我单到哪了” | 按订单号 + user_id 查（防越权） |
| “能退吗” | 按签收时间判 7 天、拆封转人工 |
| 疗效/替代药/孕妇 | 检索前规则拦截，固定话术转人工 |

## 二、架构

```
用户/平台 webhook
      │
      ▼
[main.py] /ask  /webhook/chat  /health
      │
      ▼
[src/engine.py]  结构化 → 域判断 → 红线 → 意图分类 → 路由 → worker → 审核
      │                        │
      │                        ├─ worker_product → Chroma + 重排
      │                        ├─ worker_price   → PostgreSQL
      │                        ├─ worker_order   → PostgreSQL（带 user_id）
      │                        └─ worker_refund  → PostgreSQL + 规则
      ▼
[src/config.py] config.yaml + .env      [src/logging_setup.py] JSON 日志 + rid
```

## 三、目录

```
config.yaml            全部配置（路径/阈值/开关）
main.py                服务入口（FastAPI）
src/
  config.py            读配置、补 .env
  logging_setup.py     JSON 日志、请求号
  engine.py            检索 / 意图 / 各 worker / 主流程
tests/test_eval.py     pytest 回归（60 条）
eval_set.json          测试集
output/                评测与指标存档
Dockerfile / docker-compose.yml
```

## 四、怎么跑

```bash
pip install -r requirements.txt

# 1) 建库（一次）
psql -U postgres -d shop -f orders.sql

# 2) 服务
uvicorn main:app --host 0.0.0.0 --port 8000
curl http://127.0.0.1:8000/health

# 3) 问一句
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
     -d '{"q":"适合敏感肌的化妆水有吗","user_id":"u1"}'

# 4) 回归
pytest -q
```

Docker：

```bash
docker compose up -d --build
```

## 五、关键设计

- **阈值靠数据定**：`distance_threshold` 不是拍的，是用你的语料跑出来（当前 0.72）
- **权限在 SQL 里**：订单/退款 `WHERE order_no=%s AND user_id=%s`，查不到就“没查到”
- **红线在检索前**：医疗类直接短路，不给模型编的机会
- **窗口记忆**：最近 6 轮对话 + 槽位（当前商品），指代用“标题拼接、字段用原话”
- **可观测**：每请求一行 JSON 日志（rid/uid/q/intent/cost），异常带堆栈

## 六、已知限制

- 商品数据没有“成分表”，涉及成分只能答“看详情页全成分”
- 适用肤质只有人工补的 41 款，其余答“未标注”
- 订单为模拟数据，未对接真实 OMS
- 单机部署，未做多实例与限流

## 七、评测记录

见 `output/`：每轮跑完存一份 `eval_YYYYmmdd_HHMM.json`（准确率 / 相关性 / 完整性 / token / 延迟）。
