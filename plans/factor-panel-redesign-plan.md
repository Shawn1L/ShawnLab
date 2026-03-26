# Plan: 因子看板双分页重构

> Source conversation date: `2026-03-26`
> Target entry: `scripts/research_panel.py`

## Architectural decisions

Durable decisions that apply across all phases:

- **主导航收敛**: Panel 主导航从 `总览与详情 / 多因子比较 / 高级分析 / 任务中心` 收敛为 `因子分析 / 评估任务管理` 两个主分页。
- **产品边界**: `因子分析` 只负责看结果、筛结果、比结果、下钻分析；`评估任务管理` 统一承接所有任务创建、执行监控与日志查看。
- **重构策略**: 不重写 `panel` 领域层；保留 artifact index、detail loader、params、TaskCenter 等底层能力，只重写页面编排层与交互壳层。
- **脚本入口策略**: `scripts/research_panel.py` 继续作为应用入口，但其职责缩减为初始化、路由和全局状态协调；页面渲染逻辑拆到 `src/qfrf/panel/pages/*` 与 `src/qfrf/panel/components/*`。
- **分析页约束**: 首屏只保留极简筛选、结果表、对比入口；禁止出现任何任务创建或执行类控件。
- **详情页约束**: 详情页只负责分析，不直接创建、重跑或提交任务；参数未命中结果时仅提供“去任务中心创建（自动带参）”。
- **比较能力归宿**: 多因子比较不再保留独立页面，而是由分析页结果表勾选后打开右侧 Drawer。
- **高级分析归宿**: 高级分析不再保留独立页面，而是合并进详情页 `高级分析` Tab。
- **任务中心约束**: 任务中心二级 Tab 固定为 `任务监控 / 新建任务`；所有任务类型统一从该页发起。
- **视觉方向**: 采用高密度、专业、克制的研究工作台风格；首页以结果表为核心，不以大图作主视觉；统一使用轻量状态色系统。
- **第一版非目标**: 回测 UI、Research Session 主流程、因子标签维护主流程、全量 NaN coverage 表、全局相关性矩阵、首页大图与导出区全部不进入第一版主流程。

---

## Current-state diagnosis

### Problems in current `research_panel.py`

- `scripts/research_panel.py` 同时承担总览、详情、比较、高级分析、任务创建、任务监控、导出、session、tag 等职责，页面编排层严重耦合。
- 首页混合“结果浏览”和“任务发起”语义，用户难以建立稳定心智模型。
- 首屏信息密度虽高，但不是“专业高密度”，而是“流程混叠高密度”：筛选、图表、详情入口、任务入口、导出入口堆叠在一起。
- 多因子比较与高级分析以独立页面存在，导致导航层级被功能枚举驱动，而非工作流驱动。
- 大量低频能力暴露在主流程里，稀释了研究判断的主路径。

### What should be preserved

- `artifact_index` 及结果发现逻辑
- `TaskCenter` 及任务去重/持久化/日志能力
- 单结果详情数据装载能力
- 任务参数上下文与参数校验逻辑
- 多因子比较与高级分析背后的部分数据构造逻辑

---

## Target information architecture

## Page 1: 因子分析

### First screen

首屏只承担四个动作：

- 筛选结果
- 排序结果
- 勾选结果
- 进入详情 / 发起对比

### First-screen layout

第一层：极简筛选

- 时间区间
- 因子
- label

第二层：表格操作

- 搜索框
- 已选数量
- 对比按钮
- 高级筛选入口

主体：高密度结果表

- 点击整行进入详情
- 支持勾选 2-6 个结果
- 默认按 `ic_ir` 排序
- 同时支持排序控件和表头排序

### Always-visible result columns

- `factor_name`
- `label_name`
- `start_date~end_date`
- `ic_ir`
- `mean_ic`
- `spread_ir`
- `avg_daily_coverage`
- `valid_days`

### Hidden advanced filters

通过漏斗按钮打开弹层，承接以下次级筛选项：

- 低覆盖率处理
- Coverage 阈值
- 最小有效天数

第一版不放首页主区：

- 分组数筛选
- 因子标签筛选

### Removed from first screen

- 发起批量评估任务（当前筛选）
- 发起 Coverage 任务（当前区间）
- 新建单因子评估任务整块区域
- Top 因子柱状摘要图
- 因子颜色映射说明
- 独立详情入口选择器
- 导出按钮区
- Research Session 相关操作
- 因子标签维护入口
- `Artifacts Root`
- `Refresh Index`
- 页面切换下拉框

## Compare drawer

从结果表勾选结果后打开右侧 Drawer，不再提供独立比较页面。

第一版固定内容：

- 核心指标对比表
- Rolling IC
- Quantile Returns
- Spread

第一版明确不做：

- Daily IC
- Coverage Ratio 对比图
- 统一 Y 轴 / 独立 Y 轴切换
- 主因子高亮
- 指标切换器

Drawer 关闭后保留：

- 当前筛选状态
- 当前勾选状态

## Detail page

详情页在 `因子分析` 流程内打开，承担单结果分析职责。

### Header

标题下固定上下文条，默认展示：

- 因子
- label
- 时间区间
- 分组数

`版本 / preprocessing hash` 收入 `更多参数` 区域，不作为主视觉字段。

### Parameter toolbar

默认可见参数：

- 因子
- label
- 时间区间
- 分组数

收进 `更多参数`：

- 版本
- preprocessing hash

交互规则：

- 命中已有结果时自动切换
- 未命中结果时展示明确缺失状态
- 缺失状态需要区分：`无结果 / 尚未运行 / 资源不存在`
- 主操作为：`去任务中心创建`

### Tabs

#### 概览

- 核心指标总结
- 当前参数上下文
- 一行克制的可用性判断

#### 表现分析

- Rolling IC
- Quantile Returns
- Spread
- Coverage Timeline

#### 高级分析

- 轻量 NaN / Coverage 趋势
- 当前因子 vs 其他因子相关性

第一版不做：

- Factor Distribution Histogram
- IC Histogram
- 全量 NaN coverage 表
- 全局因子相关性矩阵
- 工具型复杂筛选器

## Page 2: 评估任务管理

### Secondary tabs

- 任务监控
- 新建任务

### 任务监控

第一屏结构：

- 状态摘要卡
- 任务表

日志策略：

- 默认隐藏
- 点击任务后展开日志与参数快照

任务表常显字段：

- `task_id`
- `task_type`
- `status`
- `factor_name / factor_count`
- `label_name`
- `date_range`
- `created_at`
- `actions`

### 新建任务

任务类型切换采用顶部卡片式入口，第一版顺序：

- 单因子评估
- 批量评估
- Coverage
- 回测（隐藏）

如果从详情页跳转进入：

- 顶部显示来源上下文条
- 自动预填任务参数
- 用户确认后提交，不自动直接执行

---

## Refactor plan by file

## 1. `scripts/research_panel.py`

### Keep

- `st.set_page_config`
- index 加载与刷新时机
- `TaskCenter` 初始化与 tick
- query params 解析与同步

### Change

- 将主导航改为两个固定分页
- 移除旧的三页分发逻辑：`多因子比较 / 高级分析 / 任务中心`
- 将页面渲染委托给新的 page-level render 函数
- 将旧首页中的任务入口、详情入口、多图表堆叠拆出

### End-state responsibility

- 只负责应用入口、全局状态、路由和页面级协调

## 2. `src/qfrf/panel/pages/analysis_page.py`

### New responsibilities

- 渲染极简筛选区
- 渲染表格操作区
- 渲染高密度结果表
- 协调对比 Drawer
- 协调详情页进入

### Data dependencies

- `latest_factor_results`
- `build_overview_dataframe`
- `filter_and_sort_overview`
- query state helpers

### Must not do

- 任务创建
- coverage 任务提交
- 单因子任务提交
- session/tag 主流程操作

## 3. `src/qfrf/panel/pages/detail_page.py`

### New responsibilities

- 渲染上下文条
- 渲染参数工具栏
- 渲染 `概览 / 表现分析 / 高级分析` 三个 Tab
- 处理参数切换命中结果
- 渲染无结果缺失状态并跳任务中心

### Data dependencies

- `build_detail_context`
- `load_detail_artifacts`
- `build_rolling_ic_chart_df`
- `build_quantile_returns_chart_df`
- `build_spread_chart_df`
- `build_coverage_timeline_df`
- `find_matching_results`
- `validate_task_params`

### Must remove from current flow

- 详情内直接发任务
- “命中结果后查看/重跑”按钮组
- 详情导出主区
- histogram 图表

## 4. `src/qfrf/panel/components/compare_drawer.py`

### New responsibilities

- 接收勾选结果
- 渲染核心指标对比表
- 渲染 Rolling IC / Quantile Returns / Spread
- 保持 Drawer 内信息克制，不恢复旧比较页的大量控制器

### Reuse candidates

- `filter_compare_candidates`
- `build_comparison_summary`
- `build_metric_wide_dataframe`

## 5. `src/qfrf/panel/pages/task_management_page.py`

### New responsibilities

- 渲染 `任务监控 / 新建任务` 二级 Tab
- 统一承接所有任务创建表单
- 接收详情页来源上下文并预填

### Must centralize

- 单因子评估提交
- 批量评估提交
- Coverage 提交

### First-version exclusions

- 回测创建 UI

## 6. `src/qfrf/panel/components/task_forms.py`

### New responsibilities

- 单因子评估表单
- 批量评估表单
- Coverage 表单
- 提交前确认区

## 7. `src/qfrf/panel/components/task_table.py`

### New responsibilities

- 高密度任务表
- 状态列视觉规范
- 点击展开日志与参数快照

## 8. `src/qfrf/panel/ui_theme.py`

### New responsibilities

- CSS 变量
- 页面间距
- 表格/工具栏/上下文条样式
- 统一状态色

---

## Phases

## Phase 1: 路由与页面骨架重组

### What to build

先完成主导航重组与页面职责切分。此阶段不追求视觉完成度，而是先让应用从“四页功能枚举”切到“两页工作流”。

### Acceptance criteria

- [ ] 主导航只剩 `因子分析 / 评估任务管理`
- [ ] 旧的 `多因子比较 / 高级分析 / 任务中心` 不再作为主页面出现
- [ ] `research_panel.py` 不再直接承载所有页面渲染逻辑

---

## Phase 2: 因子分析首页重构

### What to build

交付高密度结果表首页，完成极简筛选、表格操作、高级筛选入口、点击行进详情以及勾选对比入口。

### Acceptance criteria

- [ ] 首页只展示时间区间、因子、label 三个主筛选
- [ ] 首页结果表常显字段符合既定 8 列约束
- [ ] 首页不再出现任何任务创建控件
- [ ] 首页不再出现 Top 图、颜色映射说明、独立详情选择器
- [ ] 表格支持勾选结果并打开右侧对比 Drawer

---

## Phase 3: 详情页三 Tab 重构

### What to build

将详情页改造成纯分析工作台，完成上下文条、参数工具栏、三 Tab 结构与缺失结果跳任务中心闭环。

### Acceptance criteria

- [ ] 详情页存在 `概览 / 表现分析 / 高级分析` 三个 Tab
- [ ] 默认参数工具栏只显示因子、label、时间区间、分组数
- [ ] `版本 / preprocessing hash` 收入 `更多参数`
- [ ] 参数命中已有结果时自动切换
- [ ] 参数未命中时显示可解释缺失状态，并能跳去任务中心创建
- [ ] 详情页不再出现直接发任务、重跑、histogram 图表

---

## Phase 4: 对比 Drawer 重构

### What to build

把旧独立比较页重构为首页内 Drawer，对比内容压缩为固定核心内容。

### Acceptance criteria

- [ ] 对比入口只来自分析页结果表勾选
- [ ] Drawer 只包含核心指标表、Rolling IC、Quantile Returns、Spread
- [ ] Drawer 不包含主因子高亮、指标切换、Y 轴模式切换
- [ ] Drawer 关闭后筛选与勾选状态保持不变

---

## Phase 5: 任务创建入口收口

### What to build

将所有任务创建能力从首页与详情页迁移到任务中心，并支持从详情页带来源上下文跳转。

### Acceptance criteria

- [ ] 首页与详情页不再出现任务创建或重跑入口
- [ ] 任务中心统一承接单因子评估、批量评估、Coverage 创建
- [ ] 从详情页跳转任务中心时，表单可自动预填参数
- [ ] 新建任务页存在清晰的任务类型卡片切换

---

## Phase 6: 视觉整理与回归测试

### What to build

统一状态色、工具栏、上下文条和表格密度，并补齐页面级回归测试，防止未来再次退化为“看跑混线”。

### Acceptance criteria

- [ ] 全局使用统一状态色系统
- [ ] 首页与任务页的表格密度、工具栏与上下文条视觉一致
- [ ] 回归测试覆盖两主分页、分析页去任务化、详情页缺失状态、任务中心带参创建
- [ ] 回测 UI 在第一版中不可见

---

## Explicit first-version cuts

- [ ] 不保留独立多因子比较页
- [ ] 不保留独立高级分析页
- [ ] 不保留首页任何任务快捷入口
- [ ] 不保留首页 Top 图与颜色说明
- [ ] 不保留详情页直接发任务与重跑
- [ ] 不保留详情页 histogram 图表
- [ ] 不保留全量 NaN coverage 表
- [ ] 不保留全局因子相关性矩阵
- [ ] 不保留回测 UI
- [ ] 不保留 Research Session 主流程入口
- [ ] 不保留因子标签维护主流程入口
