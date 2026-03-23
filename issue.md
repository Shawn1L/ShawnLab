# 代码审查报告 - QFRF
**审查时间**: 2026-03-23 14:48  
**代码文件**: 全项目分模块审查（`src/qfrf/*`, `scripts/*`）  
**审查者**: AI Test Engineer  
**风险等级**: 高危

## 1. 关键缺陷 (Critical Bugs)
| ID | 位置 | 问题描述 | 风险 | 修复建议 | 复现用例 |
|---|---|---|---|---|---|
| C1 | `src/qfrf/backtest/engine.py:118-185`, `src/qfrf/backtest/engine.py:192-216` | 回测主循环在 `MARKET` 事件里先 `mark_to_market()`，随后才处理当日开盘执行的 `REBALANCE -> ORDER -> FILL`。这会导致执行日的净值、持仓快照和收益序列记录的是“成交前状态”，不是“当日收盘后状态”；最后一个交易日若发生换仓，结果文件甚至不会反映这次成交后的持仓与现金。 | 回测收益曲线、最大回撤、换仓后持仓快照都存在系统性时点偏移，属于核心结果错误。 | 把净值记录放到当日所有成交处理完成之后，或明确拆成“开盘前/收盘后”两套权益记录；至少保证导出的 `equity_curve` 与 `positions` 是成交后的最终日终状态。 | 用 3 个交易日、T+1 开盘成交的最小样例运行回测，检查执行日 `equity_curve.parquet` 和 `positions.parquet`，会发现仍是前一日持仓。 |
| C2 | `src/qfrf/panel/tasks.py:71-98`, `src/qfrf/research/report.py:61-79`, `src/qfrf/backtest/engine.py:213-216`, `src/qfrf/panel/artifact_index.py:84-118`, `src/qfrf/panel/artifact_index.py:141-152` | 项目多处把 `summary.json` 的存在当成“任务/产物已完成”的信号，但研究和回测产物的实际写入顺序都是先写 `summary.json`，再写 parquet 明细文件。进程在中途异常退出时，任务恢复、产物索引、任务中心都会把半成品误判为成功或可展示结果。 | 会产生“状态成功但文件不全”的假阳性结果，直接污染任务复用、面板展示和人工分析结论。 | 统一引入原子完成协议：最后一步写 `done.marker` 或临时目录完成后原子重命名；恢复和索引逻辑必须校验完整产物集，而不是只看 `summary.json`。 | 1. 运行单因子评估或回测任务。 2. 在 `summary.json` 已生成、parquet 未全部落盘时杀进程。 3. 重启面板后观察任务/索引状态，会出现“成功但明细缺失”。 |

## 2. 安全漏洞 (Security)
| ID | CWE编号 | 漏洞类型 | 位置 | 利用场景 | 修复方案 |
|---|---|---|---|---|---|
| - | - | 本次未发现高优先级可直接利用的安全漏洞 | - | - | 保持 SQL 参数化和本地脚本路径固定策略；后续重点关注配置文件中的凭据管理与日志脱敏 |

## 3. 性能隐患 (Performance)
| ID | 问题 | 影响 | 优化策略 | 预期提升 |
|---|---|---|---|---|
| P1 | `build_factors_for_range()` 已先取了一次交易日历，但循环内调用 `build_factors_for_date()` 时没有把 `calendar` 传下去，导致每个交易日又重复触发 `_resolve_trade_date()` 和 `_history_start_date()` 的日历查询。见 `src/qfrf/factors/runner.py:224-247`, `src/qfrf/factors/runner.py:151`, `src/qfrf/factors/runner.py:180`。 | 长区间构建因子时会放大为 O(N) 次重复日历访问，尤其在依赖 MySQL 时会造成明显 I/O 开销。 | 把已获取的 `calendar` 透传给 `build_factors_for_date()`，并在内部复用同一个 `DatetimeIndex`。 | 在数百交易日区间上可显著减少重复 DB/日历解析次数。 |
| P2 | `src/qfrf/data/api.py:74-92` 中 `_resolve_trade_date()` 每次调用都全量加载共同交易日历，再把 `cal_dates` 转成 `set` 做成员判断。该路径被 `get_universe()` 等高频函数复用。 | 单日 API 在批量调用时会出现重复大查询和重复日期解析。 | 为共同日历增加缓存，或优先走 `get_universe_by_dates()` 这类批量接口。 | 高频查询场景下可减少重复 SQL 和 Pandas 解析。 |

## 4. 可维护性与规范 (Maintainability)
- **M1** (`src/qfrf/backtest/datafeed.py:105-128`): `BacktestDataFeed.get_universe()` 在 MySQL 不可用时静默 fallback 到“仅按当日行情过滤”，完全忽略 `min_history` 约束。这样同一套参数在有/无 MySQL 的环境下回测结果会不一致，而且调用方感知不到数据语义已变化。建议显式暴露 fallback 模式并记录告警，或在离线模式下补齐历史样本统计。
- **M2** (`scripts/research_panel.py:115-128`): 预处理快照字段直接做 `int(...)` 强转，坏历史产物会导致页面渲染直接异常。建议把快照解析做成显式 schema 校验，坏数据返回告警而不是抛异常。
- **M3** (`scripts/research_panel.py:1138-1288`, `scripts/research_panel.py:1471-1573`): 新建任务与详情参数重提两条流程高度重复，提交前预览、匹配已有结果、legacy 限制、重跑逻辑都分散在两套分支里，后续规则变更时非常容易出现“只修一边”的回归。建议提炼统一的单因子任务提交服务层。

## 5. 测试覆盖建议
| 功能点 | 测试类型 | 关键场景 |
|---|---|---|
| 回测净值时点 | 集成测试 | 执行日开盘成交后，`equity_curve` 和 `positions` 必须反映成交后的日终状态 |
| 任务/产物完成协议 | 故障注入测试 | 仅生成 `summary.json` 后中断进程，验证任务恢复和面板索引都不能认定为成功 |
| 离线回测一致性 | 回归测试 | MySQL 可用与不可用两种环境下，相同 `min_history` 参数应得到一致 universe |
| 快照健壮性 | 异常输入测试 | `preprocessing_snapshot.min_samples_per_day` 为 `""`、`"abc"`、`null`、负数 |
| 因子构建性能 | 基准测试 | 250+ 交易日区间构建时，日历查询次数与总耗时不应线性放大 |

## 6. 审查总结
- **代码质量评分**: 68/100
- **阻塞性问题**: 2个（必须修复）
- **建议优化**: 4项
- **总体评价**: 项目分层和测试骨架已成型，但当前在“结果完成判定”和“回测状态时点”两个核心协议上存在系统性缺陷，修复前不建议把研究面板与回测结果作为高可信产物使用。
