# QFRF 数据层

## 概览

当前数据层采用两阶段架构：

1. `Baostock -> MySQL 原始层`
2. `MySQL 原始层 -> Parquet 处理层`

原始层更新与处理层导出解耦，可独立运行。

## 当前功能

### 1) 原始数据入库（Baostock -> MySQL）

脚本：

- `python scripts/ingest_raw_to_mysql.py --mode incremental`
- `python scripts/ingest_raw_to_mysql.py --mode full`

行为：

- 入库表：
  - `daily_quotes_raw`
  - `benchmarks_raw`
  - `dividend_events_raw`（分红送转事件，新增）
- `incremental` 模式：
  - 默认更新最近 7 天（可用 `--start/--end` 覆盖）
  - 主键冲突直接跳过（`INSERT IGNORE`）
- `full` 模式：
  - 从零重建
- 断点续跑（默认开启）：
  - checkpoint 文件：`artifacts/ingestion_checkpoints/*.json`
  - 同一组参数重复运行会自动跳过已完成任务
- 终端实时进度：
  - 已完成/总数
  - 成功/失败数
  - 平均每只耗时
  - ETA

### 2) 处理层导出（MySQL -> Parquet）

脚本：

- `python scripts/export_processed_from_mysql.py --mode incremental --out_dir data/processed`
- `python scripts/export_processed_from_mysql.py --mode full --out_dir data/processed`

行为：

- `incremental` 模式：
  - 默认基于 `out_dir` 已存在产物增量导出（从最后一个已导出日期的下一天开始）
  - 如需回补/重刷区间：显式传 `--start/--end`（会重写该区间的分区文件）
- `full` 模式：
  - 清空并全量重建 `out_dir` 下的处理层产物

分红送转事件入库（新增）：

- `python scripts/ingest_dividend_events_to_mysql.py --mode incremental --year_type operate`
- 断点续跑（默认开启）：
  - checkpoint 表：`dividend_events_checkpoint`
  - 重启同命令会自动跳过已完成 `code-year-year_type` 任务
  - 如需重置断点：追加 `--reset_checkpoint`

复权因子构建（新增）：

- `python scripts/build_adj_factor_daily.py --mode incremental --adj_type backward`
- 产出表：`adj_factor_daily(date, code, adj_factor)`
- 口径支持：
  - `backward`：后复权（默认，回测与因子计算建议使用）
  - `forward`：前复权

输出：

- `data/processed/daily_by_date/date=YYYY-MM-DD/part-00000.parquet`
- `data/processed/calendar.parquet`
- `data/processed/universe/date=YYYY-MM-DD.parquet`
- `data/processed/reconcile.json`

### 3) 统一读取 API（MySQL 后端）

实现文件：`src/qfrf/data/api.py`

- `get_calendar(start, end)`
- `get_universe(date, min_history=60, exclude_st=True, require_trading=True, mode="error")`
- `load_daily(symbols, start, end, fields=None)`

### 4) 数据质量与测试

质量报告：

- `python scripts/data_quality_report.py --processed_dir data/processed --out artifacts/reports/data_quality.md`

验收测试：

- `pytest -q`

## 定时任务（Cron）

新增脚本：

- `scripts/cron_update_db.sh`

脚本会按顺序执行以下增量更新：

1. `ingest_raw_to_mysql.py`
2. `ingest_dividend_events_to_mysql.py`
3. `build_adj_factor_daily.py`

每天 21:00 执行示例（Linux crontab）：

```bash
0 21 * * * /path/to/repo/scripts/cron_update_db.sh >> /path/to/repo/artifacts/logs/cron_update_db.log 2>&1
```

## 当前业务假设

- `tradestatus == 1` 视为可交易。
- `isST == 1` 视为 ST。
- Universe 过滤规则包括：
  - 最小历史长度（`min_history`）
  - 可选 ST 剔除
  - 可选交易状态要求
  - `volume > 0` 且 `close > 0`
- 研究日历为交集：
  - 基准日历（优先 `sh.000300`，回退 `sh.000001`）
  - 个股交易日

## 仓库结构（数据层）

- `configs/data.yaml`：路径与 MySQL 配置
- `src/qfrf/common/`：配置与日志
- `src/qfrf/data/`：
  - `ingest_raw_to_mysql.py`（原始入库）
  - `export_processed_from_mysql.py`（处理层导出）
  - `api.py`（数据读取接口）
  - `schema.py`（字段映射/标准化）
- `scripts/`：
  - `ingest_raw_to_mysql.py`
  - `export_processed_from_mysql.py`
  - `data_quality_report.py`
- `tests/data/`：数据层测试集

## 后续开发方向

1. 扩展数据域：
- 行业分类
- 公司行为（分红/送转/配股/拆并）
- 财务与因子数据

2. 建立完整复权体系：
- 存储每日复权因子
- 支持原始价 / 前复权 / 后复权统一视图

3. 增强入库稳定性：
- 标的级断点续传
- 失败队列与持久化重试
- 更稳健的网络重试/退避策略

4. 优化存储与查询性能：
- MySQL 批量写入策略优化
- 大表分区策略
- Parquet 压缩与布局优化

5. 强化质量治理：
- 异常检测（分布漂移、停更、空值趋势）
- 自动生成质量报告与 CI 闸门
