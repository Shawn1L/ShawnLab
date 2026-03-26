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
    tabs_fn = getattr(st_module, "tabs", None)
    if callable(tabs_fn):
        monitor_tab, create_tab = tabs_fn(["任务监控", "新建任务"])
    else:
        monitor_tab, create_tab = _NoopContext(), _NoopContext()

    with monitor_tab:
        render_task_monitor_table(
            st_module=st_module,
            center=center,
            selected_task_id=selected_task_id,
        )

    with create_tab:
        if api is None:
            st_module.info("新建任务表单能力未加载。")
            return
        render_task_creation_forms(
            st_module=st_module,
            center=center,
            api=api,
            artifacts_root=artifacts_root,
        )
