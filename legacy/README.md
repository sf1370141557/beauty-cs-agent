# legacy/ —— 历史脚本（已废弃，仅作参考）

这些是重构前的单文件版脚本，功能已被 `app/` 下的模块取代：

| 旧脚本 | 现在的位置 |
|---|---|
| 01_load_products.py | `app/data/prep.py` |
| 02_parse_title.py | `app/data/clean.py` |
| 03_skin_manual.py | `app/data/clean.py`（人工补的 skin 会被保留） |
| 04_build_index.py | `app/data/index.py` |
| 05_ask.py | `src/engine.py` |
| 06_api.py | `main.py`（/ask /webhook /health /hub） |
| 07_gen_orders.py | 一次性造数，已执行完毕 |
| 08_eval.py / 09_metrics.py | `run_eval.py`（合并了准确率、相关性、幻觉、token、延迟） |

保留原因：里面有些细节（比如阈值对比、人工补肤质的 CSV 流程）在正文没完全复刻，留作对照。
新代码请改 `app/` / `src/`，不要改这里。
