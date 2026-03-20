# QFRF 项目说明（数据层 / 因子层 / 标签层）

## 概览

当前架构为三层流水线：

1. `Baostock -> MySQL 原始层`
2. `MySQL 原始层 -> 处理层 Parquet`
3. `处理层/原始层 -> 因子与标签 Parquet`

其中因子与标签采用按交易日分区写盘，统一 key 为 `trade_date + ts_code`。

## 功能扫描基线（代码实扫）

以下信息来自对当前工作区代码与 CLI 的实际扫描（`2026-03-19`）：

- 因子脚本：`scripts/build_factors.py` 已支持 `--merge-existing`、`--chunk-size`、checkpoint/resume、并发 workers。
- 标签脚本：`scripts/build_labels.py` 已支持 `--chunk-size`、checkpoint/resume、并发 workers。
- 因子注册表：当前可列出因子总数为 `21`（`python scripts/build_factors.py --list-factors`）。
- 因子窗口语义：早期日期保留样本，长窗口因子在历史不足时写 `NaN`，不再因最长 lookback 导致整日 `Universe empty`。
- 研究数据入口：已提供统一 `NaN` 处理函数 `prepare_research_dataset(...)`。
- 覆盖率报告：已提供 `scripts/audit/factor_nan_coverage_report.py`，用于统计每个因子的首次可用日与稳定可用日。
- 回测脚本：已提供 `scripts/run_factor_topk_backtest.py`，支持基于 `data/processed` + `data/factors` 的 TopK 因子回测。
- 人工验收脚本：已归类到 `scripts/audit/`。
- 测试规模：`pytest --collect-only -q` 当前收集到 `55` 个用例。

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
- 长窗口不足时保留样本并写 `NaN`：
  - 例如 `price_position_120`、`ret_120` 在早期日期会保留该股票行，但对应列为 `NaN`
  - 不再因为最长窗口不足而把整天样本过滤为空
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
- 未来窗口不足时 label 列写 `NaN`，保留样本行

### 6) 统一读取 API

实现：`src/qfrf/data/api.py`

- `get_calendar(start, end)`
- `get_universe(date, min_history=60, exclude_st=True, require_trading=True, mode="error")`
- `load_daily(symbols, start, end, fields=None)`
- `load_adj_factor(symbols, start, end)`

### 7) 回测引擎

脚本：

- `python scripts/run_factor_topk_backtest.py ...`

能力：

- 回测模块实现于 `src/qfrf/backtest/`
- 当前提供：
  - `BacktestDataFeed`
  - `BacktestEngine`
  - `TopKFactorStrategy`
  - `Portfolio`
  - `ExecutionModel`
  - `PortfolioConstraints`
  - `build_equity_curve / summarize_performance`
- 输入：
  - `data/processed`
  - `data/factors`
  - 可选 benchmark csv
- 当前支持：
  - `TopK` 选股
  - `daily/weekly` 调仓
  - 手续费、印花税、滑点
  - 最大持仓权重约束
  - 输出 `summary.json`、`equity_curve.parquet`、`trades.parquet`、`positions.parquet`

### 8) 因子研究评估（IC / RankIC / 分组收益）

脚本：

- `python scripts/evaluate_factor.py ...`
- `python scripts/evaluate_factor_range.py ...`

能力：

- 统一加载 `data/factors` 与 `data/labels`，按 `trade_date + ts_code` 对齐
- 提供研究侧预处理：
  - `factor_nan_policy`
  - `label_nan_policy`
  - `winsorize_method`
  - `standardize`
- 计算单因子评估结果：
  - `daily_ic.parquet`
  - `rolling_ic.parquet`
  - `daily_quantile_returns.parquet`
  - `daily_spread.parquet`
  - `factor_distribution.parquet`
  - `summary.json`
  - `report.md`
- 汇总字段口径：
  - `ic_valid_days`：实际算出 IC 的有效交易日数
  - `coverage_days`：成功加载并参与覆盖率统计的交易日数
  - `spread_unavailable_days`：因分组退化或缺少 top/bottom quantile 而无法计算 spread 的交易日数
- 支持批量输出 `artifacts/research_batch/factor_summary.csv`

### 9) 质量与测试

- 数据质量报告：
  - `python scripts/data_quality_report.py --processed_dir data/processed --out artifacts/reports/data_quality.md`
- 测试：
  - `pytest -q`
  - 当前 `pytest --collect-only -q` 收集到 `55` 个用例
  - 其中回测测试位于 `tests/backtest/`

### 10) 因子研究 Panel（Phase 1）

脚本：

- `streamlit run scripts/research_panel.py`

能力：

- 自动扫描并识别 `artifacts` 下的 research / research_batch / coverage / backtest 产物
- 生成与读取 `artifacts/panel/factor_result_index.json`
- 索引包含冻结 schema（`schema_name=qfrf.factor_result_index`，`schema_version=1`）并兼容迁移旧格式
- 索引默认路径随 `Artifacts Root` 变化（`<artifacts_root>/panel/factor_result_index.json`）
- 总览默认展示每组参数的最新成功版本，并支持查看历史版本
- 总览支持按 `ic_ir / mean_ic / spread_ir / monotonicity_score / avg_daily_coverage` 排序
- 总览支持按因子、标签、分组数、时间区间、最小有效天数筛选，并支持低覆盖率灰显/过滤
- 总览新增图表优先摘要区（Top 因子条形图 + 覆盖率/IC_IR 散点图）
- 支持导出当前筛选结果为 CSV
- 总览筛选状态持久化到 URL query 参数（可刷新、可分享链接）
- 支持 `?result_id=...` 深链接直达详情（包含历史版本）
- 详情页回测关联采用同 `factor_name + start_date + end_date` 的严格匹配，避免混入不兼容上下文
- 单因子详情已支持版本切换，并展示 `daily IC/rank IC` 与 `rolling IC` 曲线
- 可从总览进入基础详情并查看原始产物路径

## 关键工程约束（当前）

- 因子与标签分区路径固定：`date=YYYY-MM-DD/part-00000.parquet`
- 因子 key 固定：`trade_date + ts_code`
- 因子/标签的窗口不足语义统一为“保留样本，列值写 `NaN`”
- `build_factors` 在 `merge_existing=True` 时：
  - 已有分区 key 不唯一或缺 key 直接报错
  - 合并前后强校验 key 集与行数
- 构建脚本 checkpoint 签名已包含核心参数（含 `chunk_size`）

## 研究数据 NaN 规则

研究数据建议统一走 `factor + label -> prepare_research_dataset(...)`：

- 实现：`src/qfrf/factors/interface.py`
- 默认建议：
  - `factor_nan_policy="cross_section_median"`
  - `label_nan_policy="drop"`

含义：

- factor 缺失：
  - 先按 `trade_date` 做横截面中位数填充
  - 仍为空的样本再删除
- label 缺失：
  - 直接删除，不进入监督学习样本

支持的策略：

- `factor_nan_policy`
  - `cross_section_median`
  - `drop`
  - `keep`
- `label_nan_policy`
  - `drop`
  - `keep`

现有示例脚本也已接入该规则：

```powershell
python scripts/merge_factors_labels_demo.py --date 2025-01-10 --factors-dir data/factors --labels-dir data/labels --horizons 5,10 --factor-nan-policy cross_section_median --label-nan-policy drop
```

## 因子 NaN Coverage Report

新增脚本：

- `scripts/audit/factor_nan_coverage_report.py`

作用：

- 统计每个因子的：
  - `first_present_date`
  - `first_non_nan_date`
  - `stable_available_date`

其中 `stable_available_date` 默认定义为：

- `null_ratio <= 0.05`
- 连续 `20` 个交易日满足

命令示例：

```powershell
python scripts/audit/factor_nan_coverage_report.py --start 2018-01-03 --end 2026-03-18 --factors-dir data/factors
```

输出文件：

- `artifacts/reports/factor_nan_coverage_report.json`
- `artifacts/reports/factor_nan_coverage_report.csv`

当前工作区中的关键结果：

- `price_position_60`: `2018-04-02`
- `price_position_120`: `2018-07-02`
- `ret_60`: `2018-04-03`
- `ret_120`: `2018-07-03`
- `volatility_60`: `2018-04-03`
- `volume_ratio_10_60`: `2018-04-02`
- `amplitude_20`: `2018-01-29`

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
	- `src/qfrf/backtest/`
	  - `datafeed.py` / `engine.py` / `strategy.py`
	  - `portfolio.py` / `execution.py` / `risk.py`
	  - `analytics.py` / `selector.py` / `signals.py` / `events.py`
	- `src/qfrf/research/`
	  - `base.py` / `loaders.py` / `preprocess.py`
	  - `ic.py` / `quantile.py` / `metrics.py`
	  - `report.py` / `types.py`
	- `scripts/`
	  - `build_factors.py`
	  - `validate_factors_range.py`
	  - `build_labels.py`
	  - `evaluate_factor.py`
	  - `evaluate_factor_range.py`
	  - `build_adj_factor_daily.py`
  - `ingest_raw_to_mysql.py`
  - `ingest_dividend_events_to_mysql.py`
	  - `export_processed_from_mysql.py`
	  - `data_quality_report.py`
	  - `merge_factors_labels_demo.py`
	  - `run_factor_topk_backtest.py`
	  - `audit/`
	    - `audit_factor_partition_columns.py`
	    - `factor_nan_coverage_report.py`
	    - `check_factor_values_sample.py`
	    - `check_amplitude_fallback.py`
	- `tests/`
	  - `tests/factors/`
	  - `tests/labels/`
	  - `tests/backtest/`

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

### TopK 因子回测

```powershell
python scripts/run_factor_topk_backtest.py --start 2025-01-02 --end 2025-03-31 --factor_name ret_20 --k 50 --rebalance_freq weekly --benchmark sh.000300 --out_dir artifacts/backtest_ret20_top50
```

### 单因子研究评估

```powershell
python scripts/evaluate_factor.py --start 2025-01-02 --end 2025-03-31 --factors-dir data/factors --labels-dir data/labels --factor-name ret_20 --label-name label_fwd_5 --quantiles 10 --out-dir artifacts/research/ret_20/label_fwd_5
```

### 批量因子研究评估

```powershell
python scripts/evaluate_factor_range.py --start 2025-01-02 --end 2025-03-31 --factors-dir data/factors --labels-dir data/labels --factor-names ret_5,ret_10,ret_20 --label-name label_fwd_5 --out-dir artifacts/research_batch
```

### 人工验收辅助（因子分区）

```powershell
# 1) 查看某日分区全部列，并按 key/旧因子/新因子分组
python scripts/audit/audit_factor_partition_columns.py --date 2025-01-10 --factors-dir data/factors

# 2) 抽样检查 ret_120 / price_position_120 / amplitude_20 的缺失率、Inf、分位数与异常值
python scripts/audit/check_factor_values_sample.py --date 2025-01-10 --factors-dir data/factors --sample-size 500 --random-state 42

# 3) 输出各因子的首次可用日 / 稳定可用日
python scripts/audit/factor_nan_coverage_report.py --start 2018-01-03 --end 2026-03-18 --factors-dir data/factors

# 4) 检查 amplitude 是否触发 high/low 回退（未使用 adj_high/adj_low）
python scripts/audit/check_amplitude_fallback.py --date 2025-01-10 --min-history 121
```
