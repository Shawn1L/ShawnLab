from __future__ import annotations

from typing import Any

from qfrf.panel.components.task_forms import render_task_creation_forms
from qfrf.panel.components.task_table import render_task_monitor_table


class _NoopContext:
    def __enter__(self) -> "_NoopContext":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def render_task_management_page(
    *,
    st_module: Any,
    center: Any,
    selected_task_id: str | None = None,
    api: Any | None = None,
    artifacts_root: str = "artifacts",
) -> None:
    st_module.subheader("评估任务管理")
    st_module.markdown("`task-management-header-strip`")
    query_params = getattr(st_module, "query_params", {})
    source = str(query_params.get("task_source", "") or "")
    if source:
        factor = str(query_params.get("task_factor_name", "") or "-")
        label = str(query_params.get("task_label_name", "") or "-")
        st_module.info(f"来源上下文: source={source} | factor={factor} | label={label}")
    try:
        left_col, right_col = st_module.columns([2, 3])
    except Exception:
        left_col, right_col = st_module.columns(2)

    left_col.markdown("### 任务流")
    render_task_monitor_table(
        st_module=st_module,
        center=center,
        selected_task_id=selected_task_id,
    )

    right_col.markdown("### 任务工作区")
    if api is None:
        st_module.info("新建任务表单能力未加载。")
        return
    render_task_creation_forms(
        st_module=st_module,
        center=center,
        api=api,
        artifacts_root=artifacts_root,
    )
