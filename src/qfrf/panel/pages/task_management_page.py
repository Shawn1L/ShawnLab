from __future__ import annotations

from typing import Any

import pandas as pd


class _NoopContext:
    def __enter__(self) -> "_NoopContext":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def render_task_management_page(*, st_module: Any, center: Any, selected_task_id: str | None = None) -> None:
    st_module.subheader("评估任务管理")
    tabs_fn = getattr(st_module, "tabs", None)
    if callable(tabs_fn):
        monitor_tab, create_tab = tabs_fn(["任务监控", "新建任务"])
    else:
        monitor_tab, create_tab = _NoopContext(), _NoopContext()

    with monitor_tab:
        ctl1, ctl2 = st_module.columns(2)
        max_c = int(ctl1.number_input("并发上限", min_value=1, max_value=8, value=int(center.max_concurrent), step=1))
        center.set_max_concurrent(max_c)
        if ctl2.button("刷新任务状态"):
            center.tick()
        rows = center.list_tasks()
        if not rows:
            st_module.info("暂无任务。")
        else:
            table = pd.DataFrame(
                [
                    {
                        "task_id": r.get("task_id"),
                        "status": r.get("status"),
                        "type": r.get("task_type"),
                        "created_at": r.get("created_at"),
                        "started_at": r.get("started_at"),
                        "ended_at": r.get("ended_at"),
                        "retry_count": r.get("retry_count"),
                        "dedup_hits": r.get("dedup_hits"),
                        "artifact_path": r.get("artifact_path"),
                        "error": r.get("error"),
                    }
                    for r in rows
                ]
            )
            st_module.dataframe(table, use_container_width=True, hide_index=True)
            options = [str(r.get("task_id", "")) for r in rows if str(r.get("task_id", ""))]
            if options:
                selected_id = str(selected_task_id or "")
                selected_index = options.index(selected_id) if selected_id in options else 0
                selected_task_id_now = st_module.selectbox("查看任务详情", options=options, index=selected_index)
                if str(st_module.query_params.get("task_id", "")) != str(selected_task_id_now):
                    st_module.query_params["task_id"] = str(selected_task_id_now)
                task = center.get_task(selected_task_id_now)
                if isinstance(task, dict):
                    detail_df = pd.DataFrame(
                        [{"key": k, "value": str(v)} for k, v in task.items() if k not in {"params", "command"}]
                        + [
                            {"key": "params", "value": str(task.get("params", {}))},
                            {"key": "command", "value": " ".join([str(x) for x in task.get("command", [])])},
                        ]
                    )
                    st_module.dataframe(detail_df, use_container_width=True, hide_index=True)
                    st_module.markdown("**最近日志**")
                    st_module.code(center.read_task_log(selected_task_id_now, max_lines=120) or "(empty)")
                    if st_module.button("重试该任务"):
                        retried = center.retry_task(selected_task_id_now)
                        if isinstance(retried, dict):
                            st_module.info(f"已创建重试任务: {retried.get('task_id')}")
                            center.tick()
                        else:
                            st_module.warning("重试失败：未找到任务。")

    with create_tab:
        st_module.info("新建任务表单将统一迁移到该页（Phase 5）。")
