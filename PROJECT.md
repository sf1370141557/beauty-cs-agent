# 美妆电商 AI 助手 —— 项目说明（PROJECT.md）

> 甲方：杭州某美妆直播代运营小团队（12 人，6 个品牌，400 款 SKU）
> 数据：公开商品样本 + 模拟订单/库存 + 公开客服语料（**不是真实客户数据**）
> 目标：商品问答 + 查价 + 查订单 + 退换判定，答不了转人工

---

## 一、四层平台

```
                    ┌─────────────┐
                    │  中控平台    │  platform/hub.py
                    │ 判系统/权限  │
                    └──┬───┬───┬──┘
         ┌─────────────┘   │   └──────────────┐
         ▼                 ▼                  ▼
   数据平台           执行平台            评测平台
   src/ 入库          src/engine.py       run_eval.py
   sql/ 建表          意图→动作→工具      output/eval_*.json
```

被调用的系统（独立模块，对外只暴露函数）：

```
systems/order.py       订单：建单 / 付款 / 取消 / 退款
systems/inventory.py   库存：reserve / confirm / release / restock
systems/employee.py    员工：角色 → 权限
```

## 二、中控平台（一次请求七步）

```
① 识别调用方：customer（user_id） / employee（employee_id）
② 判系统：product / order / inventory / logs（规则版，可换模型）
③ 权限：员工查角色；顾客只能查自己的单，库存不开放
④ 规划：拆 step（上限 5）
⑤ 执行：每步 8 秒超时、失败重试 1 次、仍失败转人工
⑥ 审核：结果为空/越界 → 固定话术
⑦ 记录：一行 JSON（rid / caller / systems / cost）
```

## 三、数据平台

```
① 接入：商品表（Excel）、客服语料（jsonl）、订单/库存（PG）
② 清洗：标题切「品牌 + 品类词」；抽功效/容量/适用肤质
③ 补全：抽不到的进人工队列，人工补 41 款肤质（标 manual）
④ 入库：products / orders / sales_snapshots / inventory / inventory_reserves / employees
⑤ 索引：Chroma（bge-base-zh，768 维）+ 元数据（brand / sub_type / price / attrs）
```

## 四、执行平台

```
结构化 → 安全闸（红线/域外） → 意图（6 类互斥） → 行为拆分（actions[]）
      → 工具（查商品/查价/查单/退款/库存） → 审核 → 输出
多轮：槽位（当前 sku）+ 最近 6 轮窗口；追问句用标题补全，字段解析仍用原话
```

## 五、关键规则

```
红线（医疗）：治好/治愈/消炎/替代药/停药/处方/孕妇能用 → 转人工
域外：吃穿用度 → 拒
越权：SQL 必带 user_id；员工按角色
7 天无理由：按签收时间；拆封转人工
库存：reserve（扣可售，带 qty>=n 条件）→ confirm → release / restock
取消/超时：release 把数量加回
金额：应付 =（单价×数量 − 满减 − 券）× 折扣
```

## 六、评测平台

```
测试集：30 条问答（eval_set.json）+ 30 条订单（可退/超期/未签收/越权/假单号）
指标：accuracy / hallucination_rate / recall_hit / relevance / completeness
      / latency / tokens / LLM 调用次数
存档：output/eval_*.json + CSV；good_samples.jsonl 回流当 few-shot
当前：60/60 通过，幻觉 0，召回命中 1.0，平均延迟 1.3 s
```

## 七、目录

`
config.yaml                配置（路径/模型/阈值/开关）
main.py                    /ask /hub /webhook /health
app/
  hub.py                   中控平台（判系统/权限/执行/审核）
  data/prep.py             数据准备：CSV/Excel → 统一字段 → PG
  data/clean.py            清洗切片：切名字、抽功效/肤质/规格
  data/index.py            向量化：Chroma（可 --query 抽查）
  exec/flow.py             执行平台主流程（七步）
  eval/runner.py           评测平台入口
src/
  config.py                读配置 + .env
  logging_setup.py         JSON 日志 + rid
  engine.py                检索 / 意图 / 工具 / 主流程
systems/
  order.py                 订单系统（状态机 + 补偿）
  inventory.py             库存系统（reserve/confirm/release/restock）
  employee.py              员工权限（角色 → 权限）
sql/inventory_employee.sql 库存/员工建表
tests/test_eval.py         pytest 回归（32 条）
run_eval.py                评测入口
seed_inventory.py          给商品建初始库存
legacy/                    重构前的单文件脚本（仅参考）
output/                    评测存档
`

## 八、怎么跑

```bash
pip install -r requirements.txt
python -c "import psycopg2,os;from dotenv import load_dotenv;load_dotenv();\
c=psycopg2.connect(host=os.getenv('PGHOST'),port=os.getenv('PGPORT'),dbname=os.getenv('PGDATABASE'),\
user=os.getenv('PGUSER'),password=os.getenv('PGPASSWORD'));\
cur=c.cursor();cur.execute(open('sql/inventory_employee.sql',encoding='utf-8').read());c.commit()"
python seed_inventory.py
uvicorn main:app --port 8000

curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/ask  -H "Content-Type: application/json" -d '{"q":"适合敏感肌的化妆水有吗","user_id":"u1"}'
curl -X POST http://127.0.0.1:8000/hub  -H "Content-Type: application/json" -d '{"q":"查一下库存 A19759056799","caller_type":"employee","caller_id":"E003"}'
pytest -q
python run_eval.py
`

分层调用：

`ash
python -m app.data.prep 主播商品池.csv      # 数据准备
python -m app.data.clean                    # 清洗 + 抽属性
python -m app.data.index --query 适合敏感肌的化妆水   # 建索引 / 抽查
python -m app.eval.runner --quick 10        # 评测
```

## 九、已知限制

```
· 商品没有成分表 → 只能答“看详情页全成分”
· 适用肤质只有人工补的 41 款，其余“未标注”
· 订单/库存是模拟数据，未对接真实 OMS/WMS
· 快递进度需外部系统，A2A 接口预留未接
· 单机部署，未做多实例/限流/零停机
```

## 十、面试可讲的三句

```
① 数据乱（标题混写、20% 空值）→ 切名字抽属性 + 人工补，277 款结构化
② 不准（阈值/召回）→ 0.75/0.72/0.70 三档实测，选了 0.72
③ 不安全（越权/医疗）→ SQL 带 user_id、红线前移，60 条测试 60 过
```
