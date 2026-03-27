# qfrf.panel

`qfrf.panel` 是当前因子研究看板的 UI 编排层与配套辅助层。

它的职责不是实现底层因子计算，而是把已有的：

- factor result artifact
- detail artifact
- 任务中心
- 参数校验
- 导出/高级分析

组织成一个可交互的 Streamlit 工作台。

当前产品形态分为两个主工作区：

1. `因子分析`
2. `评估任务管理`

## 启动入口

本模块的实际启动入口是：

- [research_panel.py](/D:/工作/CYY/量化/scripts/research_panel.py)

本地启动方式：

```powershell
python -m streamlit run scripts/research_panel.py
```

## 模块分层

### 1. 入口编排

- [research_panel.py](/D:/工作/CYY/量化/scripts/research_panel.py)

负责：

- Streamlit 页面初始化
- 主题注入
- 主分页切换
- 将底层 panel helper 组装成页面 API

### 2. 页面层

- [analysis_page.py](/D:/工作/CYY/量化/src/qfrf/panel/pages/analysis_page.py)
- [detail_page.py](/D:/工作/CYY/量化/src/qfrf/panel/pages/detail_page.py)
- [task_management_page.py](/D:/工作/CYY/量化/src/qfrf/panel/pages/task_management_page.py)

职责：

- 页面状态编排
- 页面级 query params / session state 协调
- 工作区结构组织

当前页面语义：

- `analysis_page`
  - 顶部上下文条 + 工具条
  - 中部结果流
  - 下方全宽分析画布
- `detail_page`
  - 承担分析画布内的详情态 / 缺失态
- `task_management_page`
  - 左侧任务流
  - 右侧任务工作区

### 3. 组件层

- [analysis_workspace.py](/D:/工作/CYY/量化/src/qfrf/panel/components/analysis_workspace.py)
- [result_stream.py](/D:/工作/CYY/量化/src/qfrf/panel/components/result_stream.py)
- [preload_canvas.py](/D:/工作/CYY/量化/src/qfrf/panel/components/preload_canvas.py)
- [compare_drawer.py](/D:/工作/CYY/量化/src/qfrf/panel/components/compare_drawer.py)
- [task_table.py](/D:/工作/CYY/量化/src/qfrf/panel/components/task_table.py)
- [task_forms.py](/D:/工作/CYY/量化/src/qfrf/panel/components/task_forms.py)

职责：

- 提供可复用的页面局部结构
- 承担结果流、预加载画布、比较画布、任务表、任务表单等具体 UI 片段

说明：

- `compare_drawer.py` 目前保留了历史命名，但用户可见语义已经是“对比画布”
- `result_stream.py` 当前主要提供结果流状态标记和比较队列归一化

### 4. 领域辅助层

核心文件包括：

- [artifact_index.py](/D:/工作/CYY/量化/src/qfrf/panel/artifact_index.py)
- [overview.py](/D:/工作/CYY/量化/src/qfrf/panel/overview.py)
- [detail.py](/D:/工作/CYY/量化/src/qfrf/panel/detail.py)
- [compare.py](/D:/工作/CYY/量化/src/qfrf/panel/compare.py)
- [params.py](/D:/工作/CYY/量化/src/qfrf/panel/params.py)
- [tasks.py](/D:/工作/CYY/量化/src/qfrf/panel/tasks.py)
- [state.py](/D:/工作/CYY/量化/src/qfrf/panel/state.py)
- [session.py](/D:/工作/CYY/量化/src/qfrf/panel/session.py)
- [ui_theme.py](/D:/工作/CYY/量化/src/qfrf/panel/ui_theme.py)

职责：

- 读取/标准化 result index
- 构造 overview/detail/compare 所需数据
- 处理 query params 与页面状态
- 提供任务参数上下文与任务中心协调
- 提供主题注入与基础样式壳层

## 关键交互约定

### 因子分析页

分析画布有 4 种主要状态：

1. `preload`
   - 未选中结果时显示候选池总览
2. `detail`
   - 选中单个结果时显示详情分析
3. `compare`
   - 比较队列满足条件时显示对比画布
4. `missing`
   - query/result 参数有效但结果缺失时显示缺失态

当前优先级：

```text
compare > detail > missing > preload
```

### 详情入口

- 结果流中直接展示 `result_id`
- 支持 `?result_id=...` 深链接
- 未显式选择时，默认展示当前结果流里 `IC IR` 最高的结果
- 非法 `result_id` deep link 仍会进入缺失态，而不是被默认结果覆盖

### Compare 入口

- compare 入口直接嵌在结果流表格内
- 勾选状态存放在 `analysis_compare_queue_ids`
- 仍保留 `2-6` 条约束

### 任务管理页

任务页固定是：

- 左侧任务流
- 右侧任务工作区

保留的任务类型：

- `single_eval`
- `batch_eval`
- `coverage_report`

当前不开放：

- 回测 UI 主入口

### 缺失态跳转

当详情画布处于缺失态并点击“去任务中心创建”时，必须写入：

- `page=评估任务管理`
- `task_create_type=single_eval`

这是为了避免旧的任务类型状态粘住来源语义。

## 主题与视觉

- [ui_theme.py](/D:/工作/CYY/量化/src/qfrf/panel/ui_theme.py) 提供统一主题注入入口
- 当前主题已经稳定接入，但它仍是“工作台壳层版本”，不是最终高完成度视觉稿

如果后续继续做视觉增强，建议只在这一层和组件层做，不要同时改行为基线。

## 开发建议

### 修改页面前先看什么

如果你要改：

- 分析页结构
  - 先看 `pages/analysis_page.py`
  - 再看 `components/analysis_workspace.py` / `result_stream.py` / `preload_canvas.py`
- 详情画布
  - 先看 `pages/detail_page.py`
  - 再看 `detail.py` / `compare_drawer.py`
- 任务页
  - 先看 `pages/task_management_page.py`
  - 再看 `task_table.py` / `task_forms.py`

### 尽量不要做的事

- 不要在页面层直接重写底层 artifact schema
- 不要把 query params、session state、widget state 的优先级写散
- 不要在没有测试的情况下改比较队列和缺失态跳转逻辑

## 测试

panel 相关测试位于：

- `tests/panel/`

常用回归命令：

```powershell
pytest -q tests/panel
```

局部测试示例：

```powershell
pytest -q tests/panel/test_analysis_workspace.py
pytest -q tests/panel/test_research_panel_phase2.py
pytest -q tests/panel/test_research_panel_phase3.py
pytest -q tests/panel/test_task_management_workspace.py
```

## 文档约定

当前仓库中与 panel 直接相关、建议保留的说明文档只有：

- 本 README
- 仓库根 README 中的 panel 章节
- `docs/superpowers/specs/2026-03-27-factor-panel-ux-issue-notes.md`

过期的临时 review / plan / 中间态 redesign 文档不应继续堆积在最终提交里。

## 当前状态

截至当前版本，panel 已完成：

- 分析页工作台骨架重构
- 预加载总览态
- 结果流状态标记、`result_id` 详情入口与比较队列收口
- 详情画布 / 对比画布 / 缺失态主路径稳定
- 任务页 workspace 化
- 统一主题接入
- `tests/panel` 全量回归通过

如果后续继续推进，最值得单独开新任务的是：

1. 视觉增强
2. 更强的结果流交互表现
3. 更高完成度的任务页视觉语言
