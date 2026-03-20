# Plan: 因子研究可视化 Panel

> Source PRD: `docs/factor_research_panel_prd_zh.md`

## Architectural decisions

Durable decisions that apply across all phases:

- **应用形态**: 本地单用户研究工作台，不做多用户协作与远程调度。
- **架构边界**: 研究层与执行层解耦，只消费和管理现有 artifacts，不重写底层研究与回测引擎。
- **主导航**: `总览`、`单因子详情`、`多因子比较`、`任务中心` 四个主界面。
- **结果发现方式**: 第一版基于现有目录约定发现 research、batch research、coverage report 和 backtest 产物。
- **结果版本规则**: 每条结果必须带 `generated_at`；同参数组合默认展示最新成功版本，并允许切换历史版本。
- **结果索引模型**: 以 `factor_result` 为核心实体，键包含 `factor_name`、`label_name`、`start_date`、`end_date`、`n_quantiles`、`preprocessing_hash`、`generated_at`。
- **任务模型**: 本地异步任务，持久化状态、日志、参数快照、去重签名、产物位置；去重命中成功结果则复用结果，命中运行中任务则复用任务。
- **一致性约束**: 因子评估与回测联动必须共享一致研究上下文，禁止跨 label / 跨对齐方式直接混合结论。
- **性能约束**: 总览与比较优先加载摘要；长序列自动降采样；多因子比较限制最大因子数与最大点数；结果索引预计算摘要指标。
- **预留扩展模型**: 预留 `research_session` 与轻量因子标签体系，支持后续实验复盘与分类筛选。

---

## Phase 1: Artifact Index 与结果发现闭环

**User stories**: 1, 6, 28, 29, 53, 54

### What to build

构建本地应用的最小可用骨架，打通 artifact 扫描、结果索引、版本识别和基础浏览能力。用户可以启动应用，看到系统识别出的因子研究结果列表，查看每条结果的基础元信息，并进入某个结果的基础详情页面。该阶段重点是建立统一结果入口，终结手工翻目录的工作方式。

### Acceptance criteria

- [ ] 应用可以在本地启动，并识别当前目录约定下的 research、batch research、coverage 和 backtest artifacts。
- [ ] 系统可以生成并读取 `factor_result` 结果索引，包含核心键、`generated_at`、摘要指标和产物路径。
- [ ] 同参数组合下存在多个版本时，系统默认展示最新成功版本，并能显示历史版本列表。
- [ ] 用户可以从总览列表进入某条结果的基础详情页，并查看其对应原始产物入口。

---

## Phase 2: 总览页可筛选、可排序、可导出

**User stories**: 2, 3, 4, 5, 7, 50

### What to build

在 Phase 1 的结果发现基础上，把总览页做成真正可用于研究筛选的入口。用户可以按 `ic_ir` 默认排序，也可以切换排序指标；可以按 coverage、valid days、标签、quantiles、时间区间等条件筛选；可以看到基础摘要图表；可以把当前结果表导出为 CSV。

### Acceptance criteria

- [ ] 总览页默认按 `ic_ir` 降序展示结果，并支持切换到 `mean_ic`、`spread_ir`、`monotonicity_score`、`avg_daily_coverage` 排序。
- [ ] 总览页支持按 factor、label、quantiles、时间区间、coverage 阈值和最小有效天数筛选。
- [ ] 总览页支持低覆盖率结果灰显或过滤。
- [ ] 用户可以导出当前筛选结果表为 CSV。

---

## Phase 3A: 单因子详情页基础版

**User stories**: 8, 9, 10, 11

### What to build

先交付一个“能判断因子好不好”的详情页基础版。用户从总览进入单因子详情后，可以看到核心摘要卡片、daily IC / rank IC、rolling IC，并能在已有版本之间切换。该阶段不追求解释全貌，而是先建立单因子研究最核心的判断路径。

### Acceptance criteria

- [ ] 单因子详情页显示核心摘要卡片，包括与研究判断直接相关的关键指标。
- [ ] 单因子详情页显示 daily IC / rank IC 与 rolling IC 曲线。
- [ ] 用户可以切换同一因子的不同结果版本，并明确看到当前版本标识。
- [ ] 详情页的指标与图表来源于与当前版本一致的 artifact 集合。

---

## Phase 3B: 单因子详情页增强版

**User stories**: 12, 13, 14, 15, 16, 17, 18, 49

### What to build

在基础版之上，把详情页升级为“能解释因子为什么好或不好”的分析界面。补充 quantile returns、spread、coverage timeline、factor distribution、IC histogram，并支持参数切换时优先读取已有结果，不存在时提示用户运行。该阶段完成后，单因子分析闭环基本形成。

### Acceptance criteria

- [ ] 单因子详情页显示 quantile returns、spread、coverage timeline、factor distribution、IC histogram。
- [ ] 用户可以在详情页切换参数组合，并优先读取已有结果。
- [ ] 当匹配结果不存在时，界面明确提示用户发起新任务，而不是静默失败。
- [ ] 所有详情页图表都与当前选定的参数组合和结果版本一致。

---

## Phase 4: 异步任务中心 + 研究闭环接入

**User stories**: 27, 30, 31, 32, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 54

### What to build

把应用从“浏览结果面板”升级为“可操作研究系统”。交付一个完整的本地异步任务中心，并把它接入总览页和详情页：用户可以直接发起单因子评估、批量评估和 coverage 任务；参数缺失时可以直接运行；系统支持日志、状态、重试、历史持久化、参数快照和任务去重。

### Acceptance criteria

- [ ] 用户可以从总览页或详情页直接发起单因子评估、批量评估和 coverage 任务。
- [ ] 任务中心显示任务状态、实时日志、失败信息、产物跳转、参数快照和历史记录。
- [ ] 任务支持去重：命中成功结果则复用结果，命中运行中任务则复用任务。
- [ ] 系统支持任务重试、并发限制和应用重启后的任务历史恢复。

---

## Phase 5: 多因子图表比较页

**User stories**: 19, 20, 21, 22, 23, 24, 25, 26, 52

### What to build

交付图表优先的多因子比较页，支持 2 到 6 个因子同时比较，并支持主因子高亮、统一/独立 y 轴切换、不同标签/时间区间/分组参数下的结果对比，以及比较报告导出。该阶段完成后，系统具备真正的横向研究能力。

### Acceptance criteria

- [ ] 用户可以同时选择 2 到 6 个因子进行比较，默认比较 4 个。
- [ ] 比较页支持主因子高亮，以及统一 y 轴 / 独立 y 轴切换。
- [ ] 比较页支持跨 label、quantiles、时间区间和预处理参数的结果对比。
- [ ] 用户可以导出多因子比较报告。

---

## Phase 6: 回测联动与多回测比较

**User stories**: 33, 34, 35, 36, 37

### What to build

从单因子详情页打通 TopK 回测触发、结果保存和多回测参数比较。用户可以直接基于当前因子发起回测，采用可信默认模板，也可以保存多组参数结果，并在因子内或跨因子进行回测比较。该阶段完成后，研究结果和策略验证真正联动起来。

### Acceptance criteria

- [ ] 用户可以从因子详情页直接发起 TopK 回测。
- [ ] 系统为回测提供一套可信默认模板，并允许用户调整关键参数。
- [ ] 同一因子支持保存多组回测结果，并进行横向比较。
- [ ] 回测展示与研究结果联动时遵守统一研究上下文与时间对齐约束。

---

## Phase 7: 高级分析与 P1 增强

**User stories**: 51, 52, 55

### What to build

在 MVP 基础上扩展高级研究能力，包括 PNG/PDF/Markdown 导出、NaN coverage 专区、因子相关性矩阵、research session 组织能力和轻量因子标签体系。该阶段的目标是让工作台更适合长期复盘、因子管理与进一步扩展。

### Acceptance criteria

- [ ] 用户可以导出单因子详情为 PNG、PDF 和 Markdown。
- [ ] 系统提供专门的 NaN coverage 分析视图和因子相关性矩阵视图。
- [ ] 系统支持以 research session 组织一组任务、参数与结果。
- [ ] 系统支持轻量因子标签体系，便于因子分类和筛选。

