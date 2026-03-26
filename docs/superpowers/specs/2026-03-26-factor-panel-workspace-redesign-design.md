# Factor Panel Workspace Redesign Design

> Date: 2026-03-26
> Scope: `scripts/research_panel.py`, `src/qfrf/panel/pages/*`, `src/qfrf/panel/components/*`, `src/qfrf/panel/ui_theme.py`
> Status: Approved design

## Goal

将当前 panel 从“功能可用但像脚本工具”的界面，重构为一个完整的专业研究工作台。

目标不是增加功能，而是在保留现有核心能力的前提下，彻底重做以下内容：

- 信息架构表达
- 视觉语言
- 页面布局
- 交互反馈
- 因子分析与任务管理之间的工作流衔接

最终产物应更接近飞书等专业办公软件的秩序感，同时保留数据分析场景需要的高密度信息表达和图表存在感。

## Non-Goals

以下内容不在本次设计范围内：

- 引入新的研究功能或新的任务类型
- 恢复第一版已明确裁剪的回测 UI
- 改写 panel 底层领域逻辑、artifact index、TaskCenter、图表数据构造逻辑
- 用复杂动画替代信息层级设计

## Product Direction

### Chosen direction

用户已确认以下方向：

- 工作模式：分析驾驶舱
- 右侧区域：常驻详情画布
- 视觉气质：飞书式秩序感 + 更强的数据可视化存在感
- 范围：覆盖整个 panel，而非只改分析页
- 重构强度：中度重构

### Resulting product principle

整个 panel 固定为两个主工作模式：

1. `因子分析`
   - 负责结果浏览、筛选、比较、分析判断
2. `评估任务管理`
   - 负责任务创建、任务监控、日志查看、重试执行

产品核心分工必须稳定：

- 因子分析：做判断
- 评估任务管理：做执行

## Information Architecture

### Main navigation

主导航继续保留两主分页，不新增第三分页：

- `因子分析`
- `评估任务管理`

本次不改主分页数量，但允许重排分页内部结构和关键交互路径。

### Analysis workspace

新的 `因子分析` 页面采用“结果流驾驶舱”结构：

- 顶部：全局状态条
- 次顶部：主工具条
- 左侧主区：高密度结果流表格
- 右侧常驻区：分析画布

右侧分析画布承担四种状态：

- 空态：尚未选中结果
- 单结果详情态：当前选中结果的核心分析
- 对比态：已加入比较队列的多个结果对比
- 缺失态：参数合法但缺结果 / 参数无效 / 资源不存在

详情不再被用户感知为“跳到另一个页面”，而是当前工作区的一部分。

### Task management workspace

新的 `评估任务管理` 页面采用“任务流 + 工作区”结构：

- 顶部：页头上下文条
- 左侧：任务流列表 / 任务监控区
- 右侧：任务工作区

右侧工作区根据上下文切换：

- 新建任务模式
- 选中任务详情模式
- 来源带参模式

不再依赖用户在多个 tab 之间理解工作流，默认体验应是“左边看流，右边做事”。

## Analysis Page Design

### 1. Global context strip

放置在页面标题下，用于持续提供全局研究上下文，而不是作为功能容器。

包含：

- 当前数据范围
- 候选结果数量
- 当前索引时间
- 当前视图标签或筛选摘要

表现形式：

- 轻量、横向、克制
- 不使用大 KPI 卡片堆叠
- 更接近专业办公软件页头信息带

### 2. Main toolbar

主工具条承接所有高频交互。

默认常显内容：

- 时间区间
- 因子筛选
- label 筛选
- 搜索
- 排序
- 比较入口
- 更多筛选入口

低频项目不直接散落在主区，而是进入独立筛选面板。

### 3. Filter panel

替代当前简陋的 expander 式高级筛选。

承接：

- 低覆盖率处理模式
- Coverage 阈值
- 最小有效天数
- 预留二级筛选扩展位，但第一版不新增业务筛选项

交互要求：

- 更像办公软件的侧边筛选层或下拉筛选层
- 展开/收起有明确空间边界
- 不破坏主区布局稳定性

### 4. Result stream table

左侧主体区不再被呈现为“裸 dataframe”，而是被设计为“可操作结果流”。

每一行至少要有以下视觉状态：

- default
- hover
- selected
- compare-queued

每一行至少承载以下动作：

- 选中当前结果并驱动右侧画布
- 加入比较队列

结果流默认保留高密度表格表达，但视觉上更接近专业列表，而不是默认表格控件。

默认展示字段仍以当前 Phase 2 的核心字段为主：

- factor_name
- label_name
- date_range
- ic_ir
- mean_ic
- spread_ir
- avg_daily_coverage
- valid_days

### 5. Compare queue

比较交互不再让用户主要依赖“先多选再打开”的笨重流程。

改为轻量比较队列：

- 行内可加入/移除比较
- 工具条显示当前比较数量
- 进入对比态时右侧画布直接切换为比较画布

必须保留：

- 2-6 个结果约束
- 队列可见反馈
- 比较状态在筛选变化下的合理保留或清理规则

### 6. Persistent analysis canvas

右侧常驻分析画布是本次重构的中心。

#### Single-result mode

包含：

- 结果标题和上下文条
- 核心指标摘要
- Rolling IC
- Quantile Returns
- Spread
- Coverage Timeline
- 高级分析入口

#### Compare mode

包含：

- 核心指标对比摘要
- Rolling IC 对比
- Quantile Returns 对比
- Spread 对比

#### Missing state mode

需要继续区分：

- 无结果
- 尚未运行
- 资源不存在

并提供稳定主动作：

- 去任务中心创建

## Detail Interaction Model

虽然不再让用户感知为独立详情页，但右侧画布内部仍保留详情信息结构。

### Internal sections

右侧画布内部建议使用分段式内容组织，而不是页面跳转：

- 概览
- 表现分析
- 高级分析

可以使用 tabs，也可以使用 segmented control，但必须保持局部切换，不影响左侧结果流。

### Parameter toolbar

参数工具栏继续保留，但只出现在右侧画布内部。

常显：

- 因子
- label
- 时间区间
- 分组数

折叠到更多参数：

- preprocessing hash
- 版本

交互约束：

- 参数变化优先驱动当前画布刷新
- 命中已有结果时自动切换
- 未命中时进入缺失态

## Task Management Page Design

### 1. Header context strip

说明该页承接任务监控与任务创建，并明确与分析页的关系。

如果从详情页带参跳转，需要额外显示来源条：

- 来源页面
- 来源因子/label/时间范围/分组数
- 当前默认任务类型

### 2. Task flow list

左侧任务区不再是单纯“日志表”，而是任务流。

每条任务至少显示：

- task_id
- task_type
- status
- factor_name 或 factor_count
- label_name
- date_range
- created_at
- actions

点击某条任务后，右侧工作区切为该任务详情。

### 3. Task workspace

右侧区统一承接：

- 新建任务参数编辑
- 任务日志查看
- 参数快照查看
- 重试操作

要求：

- 保持单一工作区语言
- 不让“新建任务”和“任务详情”看起来像两个完全不同的页面

### 4. Task type switcher

保留三类任务：

- 单因子评估
- 批量评估
- Coverage

对用户主视图表现为专业模式切换器，不再依赖下拉框作为主交互。

底层仍可保留兼容 `selectbox` 逻辑，用于状态管理和测试稳定性。

### 5. Retry behavior

重试任务成功后，界面必须自动聚焦到新 retry 任务，避免仍停留在旧任务详情。

## Visual Language

### Core mood

整体视觉语言应满足以下关键词：

- professional
- orderly
- quiet
- sharp
- analytical

不是默认 Streamlit 页面，也不是炫技型 dashboard。

### Color system

建议采用浅色专业底盘：

- 背景：冷灰蓝层次，而非纯白
- 内容面板：高亮但克制
- 主强调色：冷静蓝
- 状态色：低饱和成功/警告/失败色

图表颜色需要独立于系统状态色，避免视觉角色混淆。

### Component language

统一以下组件的观感：

- context strip
- toolbar strip
- result list row
- analysis canvas card
- task row
- status tag
- segmented switcher
- compare queue indicator

要求：

- 边界清楚
- 密度高但不拥挤
- 强调当前焦点
- 不用多余装饰弥补层级不足

## Motion and Feedback

只保留少量高价值动效。

### Required motion

1. 结果行选中
- 左侧选中后，右侧画布局部过渡更新

2. 比较队列加入/移除
- 需要清晰反馈当前是否已加入对比上下文

3. 右侧画布状态切换
- 单结果 / 对比 / 空态 / 缺失态切换时过渡要稳定

4. 筛选面板展开/收起
- 有明确空间变化，不应像突然出现的表单块

### Explicit exclusions

不做：

- 炫技动画
- 大面积玻璃拟态
- 过深终端风
- 大面积仪表盘卡片堆砌

## State Model

为避免继续出现“功能能用但交互不专业”的问题，本次必须显式定义状态优先级。

### Analysis state

需要被统一管理的状态：

- 当前主分页
- 当前筛选条件
- 当前搜索词
- 当前排序
- 当前选中结果
- 当前比较队列
- 右侧画布模式
- 右侧详情参数状态

### Task state

需要被统一管理的状态：

- 当前任务类型
- 来源参数上下文
- 当前选中任务 ID
- 当前工作区模式（新建/查看）

### Priority rules

必须遵守：

- 明确 query params 与 session state 的优先级
- 来自详情页的强语义跳转优先于旧页面残留状态
- 重试任务成功后，新的 task_id 优先于旧 task_id
- 隐藏的 legacy/backtest 模式不得通过旧 state 被重新暴露

## Testing Requirements

本次 redesign 不是“只看视觉”，必须补足行为回归。

至少覆盖：

1. 分析页布局状态
- 左侧结果流 + 右侧常驻画布的主结构存在
- 比较队列状态变化正确

2. 详情画布行为
- 选中结果驱动画布刷新
- 参数变化命中已有结果
- 参数未命中时进入正确缺失态

3. 任务页行为
- 来源带参跳转不会被旧任务类型状态覆盖
- 重试后自动聚焦新任务
- 回测 UI 仍然不可见

4. 主题与样式接入
- 全局主题注入
- 页面级 strip / toolbar 样式接入点稳定

## File-Level Design Impact

预计主要影响以下文件：

- `scripts/research_panel.py`
  - 保持入口职责，负责注入主题、路由和全局状态协调
- `src/qfrf/panel/ui_theme.py`
  - 升级为完整工作台主题系统与基础 UI helper
- `src/qfrf/panel/pages/analysis_page.py`
  - 重构为驾驶舱主页面编排层
- `src/qfrf/panel/pages/detail_page.py`
  - 转为右侧画布内容编排器
- `src/qfrf/panel/components/compare_drawer.py`
  - 重构为对比画布组件，保留现有数据复用能力但不再以 Drawer 作为最终产品语义
- `src/qfrf/panel/pages/task_management_page.py`
  - 收敛为任务工作台编排层
- `src/qfrf/panel/components/task_table.py`
  - 演化为任务流组件
- `src/qfrf/panel/components/task_forms.py`
  - 演化为任务工作区中的参数编辑器

## Recommended Implementation Direction

推荐分阶段推进，但所有阶段都应围绕同一产品语言：

1. 先重做分析页骨架和右侧常驻画布
2. 再统一详情画布、对比态和空态/缺失态
3. 再重做任务管理页为任务工作台
4. 最后统一视觉主题、交互动效和回归测试

## Open Constraints Resolved

本设计已明确以下约束：

- 不增加新功能，只重构产品表达与交互方式
- 保留两主分页，不新增主分页
- 覆盖整个 panel，而不是局部换皮
- 采用中度重构，不做完全自由改造
- 右侧分析区域为常驻画布，而不是弹出层

## Summary

这次 redesign 的本质不是“做得更好看”，而是把 panel 从研究脚本 UI 变成可持续使用的专业工作台。

判断标准不是颜色和圆角，而是：

- 是否形成稳定心智模型
- 是否让“判断”和“执行”分离清楚
- 是否让左侧结果流与右侧画布形成连续操作
- 是否让任务管理成为真正的执行工作区


