# QFRF 项目说明（数据层 / 因子层 / 标签层）

## 概览

当前架构为三层流水线：

1. `Baostock -> MySQL 原始层`
2. `MySQL 原始层 -> 处理层 Parquet`
3. `处理层/原始层 -> 因子与标签 Parquet`

其中因子与标签采用按交易日分区写盘，统一 key 为 `trade_date + ts_code`。

## 功能扫描基线（代码实扫）

以下信息来自对当前工作区代码与 CLI 的实际扫描（`2026-03-16`）：

- 因子脚本：`scripts/build_factors.py` 已支持 `--merge-existing`、`--chunk-size`、checkpoint/resume、并发 workers。
- 标签脚本：`scripts/build_labels.py` 已支持 `--chunk-size`、checkpoint/resume、并发 workers。
- 因子注册表：当前可列出因子总数为 `21`（`python scripts/build_factors.py --list-factors`）。
- 人工验收脚本：已归类到 `scripts/audit/`。
- 测试规模：`pytest --collect-only -q` 收集到 `36` 个用例；最近一次全量执行结果为 `36 passed`。

## 当前已实现功能

### 1) 原始数据入库（Baostock -> MySQL）

脚本：

- `python scripts/ingest_raw_to_mysql.py --mode incremental`
- `python scripts/ingest_raw_to_mysql.py --mode full`
- `python scripts/ingest_dividend_events_to_mysql.py --mode incremental --year_type operate`

能力：

- 入库表：
  - `daily_quotes_raw`
  - `benchmarks_raw`
  - `dividend_events_raw`
- 增量 / 全量两种模式
- 断点续跑：
  - 行情：`artifacts/ingestion_checkpoints/*.json`
  - 分红：`dividend_events_checkpoint` 表
- 进度显示支持 `done/failed/avg/eta`，断点恢复后按本轮实际执行任务计算 `avg/eta`

### 2) 复权因子构建（MySQL）

脚本：

- `python scripts/build_adj_factor_daily.py --mode incremental --adj_type backward`

能力：

- 输出表：`adj_factor_daily(date, code, adj_factor)`
- 支持 `backward`（后复权）和 `forward`（前复权）

### 3) 处理层导出（MySQL -> Parquet）

脚本：

- `python scripts/export_processed_from_mysql.py --mode incremental --out_dir data/processed`
- `python scripts/export_processed_from_mysql.py --mode full --out_dir data/processed`

输出：

- `data/processed/daily_by_date/date=YYYY-MM-DD/part-00000.parquet`
- `data/processed/universe/date=YYYY-MM-DD.parquet`
- `data/processed/calendar.parquet`
- `data/processed/reconcile.json`

### 4) 因子层构建与校验

脚本：

- `python scripts/build_factors.py ...`
- `python scripts/validate_factors_range.py ...`

能力：

- 因子注册/依赖/lookback 统一管理（registry）
- 分区输出：`data/factors/date=YYYY-MM-DD/part-00000.parquet`
- 支持 catalog 输出：`data/factors/_meta/factor_catalog.json`
- 支持断点续跑与并发构建
- 支持 `--chunk-size` 分块构建（range 模式）以复用面板加载
- 支持 `--merge-existing`：增量补算新因子时与既有分区按 key 合并，保留未重算旧列，同名列覆盖
- 校验能力：缺失率、Inf、分布统计、区间报告

当前基础技术因子（已接入）：

- 动量：`ret_1, ret_3, ret_5, ret_10, ret_20, ret_60, ret_120`
- 波动率：`volatility_5, volatility_10, volatility_20, volatility_60`
- 成交量：`volume_ratio_5_20, volume_mean_5, volume_mean_20, volume_std_20, volume_ratio_10_60`
- 价格位置：`price_position_20, price_position_60, price_position_120`
- 振幅：`amplitude_5, amplitude_20`

### 5) 标签层构建

脚本：

- `python scripts/build_labels.py ...`

能力：

- 前瞻收益标签：`label_fwd_{horizon}`
- 分区输出：`data/labels/date=YYYY-MM-DD/part-00000.parquet`
- 支持断点续跑与并发
- 支持 `--chunk-size` 分块构建（range 模式）复用面板加载

### 6) 统一读取 API

实现：`src/qfrf/data/api.py`

- `get_calendar(start, end)`
- `get_universe(date, min_history=60, exclude_st=True, require_trading=True, mode="error")`
- `load_daily(symbols, start, end, fields=None)`
- `load_adj_factor(symbols, start, end)`

### 7) 质量与测试

- 数据质量报告：
  - `python scripts/data_quality_report.py --processed_dir data/processed --out artifacts/reports/data_quality.md`
- 测试：
  - `pytest -q`
  - 最近一次本地全量结果：`2026-03-16`，`36 passed`

## 关键工程约束（当前）

- 因子与标签分区路径固定：`date=YYYY-MM-DD/part-00000.parquet`
- 因子 key 固定：`trade_date + ts_code`
- `build_factors` 在 `merge_existing=True` 时：
  - 已有分区 key 不唯一或缺 key 直接报错
  - 合并前后强校验 key 集与行数
- 构建脚本 checkpoint 签名已包含核心参数（含 `chunk_size`）

## 项目结构

- `configs/data.yaml`：路径与 MySQL 配置
- `src/qfrf/common/`
  - `config.py`：配置加载
  - `logging.py`：日志工具
  - `checkpoint.py`：JSON checkpoint
  - `mysql.py`：MySQL 配置与引擎公共能力
  - `stock.py`：股票代码判定与 Baostock 结果解析公共能力
- `src/qfrf/data/`
  - `ingest_raw_to_mysql.py`
  - `ingest_dividend_events_to_mysql.py`
  - `adj_factor_builder.py`
  - `export_processed_from_mysql.py`
  - `api.py`
  - `schema.py`
- `src/qfrf/factors/`
  - `registry.py` / `runner.py` / `panel.py` / `validators.py` / `reporting.py`
  - `momentum.py` / `volatility.py` / `liquidity.py` / `volume.py` / `price_position.py` / `amplitude.py`
- `src/qfrf/labels/`
  - `builder.py`
- `scripts/`
  - `build_factors.py`
  - `validate_factors_range.py`
  - `build_labels.py`
  - `build_adj_factor_daily.py`
  - `ingest_raw_to_mysql.py`
  - `ingest_dividend_events_to_mysql.py`
  - `export_processed_from_mysql.py`
  - `data_quality_report.py`
  - `merge_factors_labels_demo.py`
  - `audit/`
    - `audit_factor_partition_columns.py`
    - `check_factor_values_sample.py`
    - `check_amplitude_fallback.py`
- `tests/`
  - `tests/factors/`
  - `tests/labels/`

## 常用命令示例

### 因子（区间 + 分块 + 断点）

```powershell
python scripts/build_factors.py --start 2025-01-01 --end 2025-03-01 --out-dir data/factors --chunk-size 20 --workers 4
```

### 因子补算并保留旧列

```powershell
python scripts/build_factors.py --date 2025-01-10 --factors ret_1,ret_3,ret_10,ret_120 --out-dir data/factors --overwrite --merge-existing
```

### 标签（区间 + 分块）

```powershell
python scripts/build_labels.py --start 2025-01-01 --end 2025-03-01 --out-dir data/labels --chunk-size 20 --workers 4
```

### 人工验收辅助（因子分区）

```powershell
# 1) 查看某日分区全部列，并按 key/旧因子/新因子分组
python scripts/audit/audit_factor_partition_columns.py --date 2025-01-10 --factors-dir data/factors

# 2) 抽样检查 ret_120 / price_position_120 / amplitude_20 的缺失率、Inf、分位数与异常值
python scripts/audit/check_factor_values_sample.py --date 2025-01-10 --factors-dir data/factors --sample-size 500 --random-state 42

# 3) 检查 amplitude 是否触发 high/low 回退（未使用 adj_high/adj_low）
python scripts/audit/check_amplitude_fallback.py --date 2025-01-10 --min-history 121
```
