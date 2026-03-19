# 因子层现状（实现与产出）

更新时间：2026-03-19

## 1. 已实现功能

### 1.1 因子定义与注册

内置因子通过注册表统一管理，可列出/获取/查询规格：
- 因子注册与查询：`src/qfrf/factors/registry.py`
- 已注册基础因子（当前）：
  `ret_1`、`ret_3`、`ret_5`、`ret_10`、`ret_20`、`ret_60`、`ret_120`、
  `volatility_5`、`volatility_10`、`volatility_20`、`volatility_60`、
  `volume_ratio_5_20`、`volume_mean_5`、`volume_mean_20`、`volume_std_20`、`volume_ratio_10_60`、
  `price_position_20`、`price_position_60`、`price_position_120`、
  `amplitude_5`、`amplitude_20`
- 每个因子包含：`name`、`dependencies`、`lookback`（回看窗口）

### 1.2 面板加载（MySQL -> Panel）

按股票列表与日期区间拉取因子计算所需的面板数据（包含复权价列等）：
- 面板加载：`src/qfrf/factors/panel.py`
- 依赖的数据 API：`qfrf.data.api`（例如 `load_daily/load_adj_factor/get_calendar/get_universe`）

### 1.3 单日/区间因子构建（写 Parquet 分区）

核心构建入口：
- 单日构建：`build_factors_for_date(...)`，实现见 `src/qfrf/factors/runner.py`
- 区间构建：`build_factors_for_range(...)`，实现见 `src/qfrf/factors/runner.py`

构建逻辑要点：
- 交易日解析支持 `mode=previous/error`（遇到非交易日可回退到最近交易日或直接报错）
- Universe 由 `get_universe()` 从 MySQL 原始行情表筛选得到
- 因子构建默认只要求基础可交易样本进入 Universe；长窗口不足时保留样本并将对应因子列写为 `NaN`
- 不再因最长 lookback 不足而把整日样本过滤为空（例如早期日期的 `ret_120` / `price_position_120`）

脚本入口（支持并发、断点续跑、失败记录、写入 catalog）：
- `scripts/build_factors.py`
  - 断点：`artifacts/ingestion_checkpoints/factors_*.json`
  - 支持：`--workers`、`--resume/--no-resume`、`--checkpoint-enabled/--no-checkpoint`、`--stop-on-error`
  - 写入：`data/factors/_meta/factor_catalog.json`（记录本次选择的因子与规格）

### 1.4 因子读取、与标签合并

- 读取某日横截面（含 key 标准化与唯一性检查）：`load_factor_cross_section(...)`，实现见 `src/qfrf/factors/interface.py`
- 因子-标签合并（one-to-one 校验）：`merge_factors_with_labels(...)`，实现见 `src/qfrf/factors/interface.py`
- 研究数据统一入口（合并后统一处理 `NaN`）：`prepare_research_dataset(...)`
- 合并示例脚本：`scripts/merge_factors_labels_demo.py`

研究数据默认建议：
- `factor_nan_policy="cross_section_median"`
- `label_nan_policy="drop"`

含义：
- factor 缺失：先按 `trade_date` 横截面中位数填充，仍为空的样本再删除
- label 缺失：直接删除，不进入监督学习样本

支持策略：
- `factor_nan_policy`: `cross_section_median` / `drop` / `keep`
- `label_nan_policy`: `drop` / `keep`

### 1.5 质量校验与报告

- 单日校验指标：缺失率、Inf 计数、每日股票数量、分布统计等，实现在 `src/qfrf/factors/validators.py`
- 区间校验与报告输出（JSON + Markdown），实现在 `src/qfrf/factors/reporting.py`
- 脚本入口：`scripts/validate_factors_range.py`
- 因子 `NaN coverage report`：`scripts/audit/factor_nan_coverage_report.py`

`NaN coverage report` 用于统计每个因子的：
- `first_present_date`
- `first_non_nan_date`
- `stable_available_date`

默认稳定可用定义：
- `null_ratio <= 0.05`
- 连续 `20` 个交易日满足

## 2. 已生产的数据（当前工作区）

### 2.1 因子数据

目录：`data/factors/`
- 分区文件：`data/factors/date=YYYY-MM-DD/part-00000.parquet`
- 元信息：`data/factors/_meta/factor_catalog.json`（每次运行 `build_factors.py` 会覆盖为“本次选择的因子集合”）

当前统计（按分区目录扫描）：
- 分区日期数：1988
- 最早日期：2018-01-03
- 最晚日期：2026-03-18

### 2.2 标签数据（用于因子-标签合并）

目录：`data/labels/`
- 分区文件：`data/labels/date=YYYY-MM-DD/part-00000.parquet`

当前统计（按分区目录扫描）：
- 分区日期数：1989
- 最早日期：2018-01-02
- 最晚日期：2026-03-18

## 3. 常用命令

### 3.1 构建因子

单日：
```powershell
python scripts/build_factors.py --date 2025-01-10 --factors ret_1,ret_3,ret_10,ret_120,volatility_5,volatility_10,volatility_60,volume_mean_5,volume_mean_20,volume_std_20,volume_ratio_10_60,price_position_20,price_position_60,price_position_120,amplitude_5,amplitude_20 --out-dir data/factors --overwrite
```

区间（并发 + 断点续跑默认开启）：
```powershell
python scripts/build_factors.py --start 2018-01-02 --end 2026-03-18 --factors ret_1,ret_3,ret_10,ret_120,volatility_5,volatility_10,volatility_60,volume_mean_5,volume_mean_20,volume_std_20,volume_ratio_10_60,price_position_20,price_position_60,price_position_120,amplitude_5,amplitude_20 --out-dir data/factors --workers 2
```

### 3.2 构建标签

```powershell
python scripts/build_labels.py --date 2025-01-10 --horizons 5,10 --out-dir data/labels --overwrite
```

### 3.3 合并因子与标签

```powershell
python scripts/merge_factors_labels_demo.py --date 2025-01-10 --factors-dir data/factors --labels-dir data/labels --horizons 5,10 --factor-nan-policy cross_section_median --label-nan-policy drop
```

说明：
- 该 demo 默认只做读取与合并，会读取 `data/factors/date=...` 与 `data/labels/date=...` 的分区文件。
- 若标签分区缺失，会直接报错；需要自动生成标签时，使用脚本的 `--build-labels-if-missing`（仅会生成 label 文件，不会生成 factor 文件）。

### 3.4 因子 NaN Coverage Report

```powershell
python scripts/audit/factor_nan_coverage_report.py --start 2018-01-03 --end 2026-03-18 --factors-dir data/factors
```

输出：
- `artifacts/reports/factor_nan_coverage_report.json`
- `artifacts/reports/factor_nan_coverage_report.csv`

当前工作区关键结果：
- `price_position_60`: `2018-04-02`
- `price_position_120`: `2018-07-02`
- `ret_60`: `2018-04-03`
- `ret_120`: `2018-07-03`
- `volatility_60`: `2018-04-03`
- `volume_ratio_10_60`: `2018-04-02`
- `amplitude_20`: `2018-01-29`

