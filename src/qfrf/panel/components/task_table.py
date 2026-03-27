from __future__ import annotations

from typing import Any

import pandas as pd


def _task_factor_cell(task: dict[str, Any]) -> str:
    params = task.get("params", {})
    if not isinstance(params, dict):
        params = {}
    factor_name = str(params.get("factor_name", "")).strip()
    if factor_name:
        return factor_name
    factor_names = params.get("factor_names", [])
    if isinstance(factor_names, list):
        clean = [str(x).strip() for x in factor_names if str(x).strip()]
        if len(clean) == 1:
            return clean[0]
        if len(clean) > 1:
            return f"{len(clean)} factors"
    return "-"


def _task_label_cell(task: dict[str, Any]) -> str:
    params = task.get("params", {})
    if not isinstance(params, dict):
        params = {}
    label_name = str(params.get("label_name", "")).strip()
    return label_name or "-"


def _task_date_range_cell(task: dict[str, Any]) -> str:
    params = task.get("params", {})
    if not isinstance(params, dict):
        params = {}
    start_date = str(params.get("start_date", "")).strip()
    end_date = str(params.get("end_date", "")).strip()
    if start_date and end_date:
        return f"{start_date}~{end_date}"
    if start_date:
        return start_date
    if end_date:
        return end_date
    return "-"


def render_task_monitor_table(
    *,
    st_module: Any,
    state_module: Any | None = None,
    center: Any,
    selected_task_id: str | None = None,
) -> None:
    state = state_module if state_module is not None else st_module
    ctl1, ctl2 = st_module.columns(2)
    max_c = int(ctl1.number_input("并发上限", min_value=1, max_value=8, value=int(center.max_concurrent), step=1))
    center.set_max_concurrent(max_c)
    if ctl2.button("刷新任务状态"):
        center.tick()
    rows = center.list_tasks()
    if not rows:
        st_module.info("暂无任务。")
        return

    status_counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get("status", "")).strip() or "unknown"
        status_counts[status] = status_counts.get(status, 0) + 1
    s1, s2, s3, s4 = st_module.columns(4)
    s1.metric("Queued", int(status_counts.get("queued", 0)))
    s2.metric("Running", int(status_counts.get("running", 0)))
    s3.metric("Success", int(status_counts.get("success", 0)))
    s4.metric("Failed", int(status_counts.get("failed", 0) + status_counts.get("error", 0)))

    table = pd.DataFrame(
        [
            {
                "task_id": str(r.get("task_id", "")),
                "task_type": str(r.get("task_type", "")),
                "status": str(r.get("status", "")),
                "factor_name / factor_count": _task_factor_cell(r),
                "label_name": _task_label_cell(r),
                "date_range": _task_date_range_cell(r),
                "created_at": str(r.get("created_at", "")),
                "actions": "查看",
            }
            for r in rows
            if isinstance(r, dict)
        ]
    )
    st_module.dataframe(table, use_container_width=True, hide_index=True)

    options = [str(r.get("task_id", "")) for r in rows if isinstance(r, dict) and str(r.get("task_id", ""))]
    if not options:
        return
    selected_id = str(selected_task_id or "")
    selected_index = options.index(selected_id) if selected_id in options else 0
    selected_task_id_now = st_module.selectbox("查看任务详情", options=options, index=selected_index)
    state_query_params = getattr(state, "query_params", {})
    if hasattr(state_query_params, "get") and str(state_query_params.get("task_id", "")) != str(selected_task_id_now):
        state_query_params["task_id"] = str(selected_task_id_now)
    task = center.get_task(selected_task_id_now)
    if not isinstance(task, dict):
        return
    with st_module.expander("日志与参数快照", expanded=False):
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
                retried_task_id = str(retried.get("task_id", "")).strip()
                if retried_task_id and hasattr(state_query_params, "__setitem__"):
                    state_query_params["task_id"] = retried_task_id
                center.tick()
            else:
                st_module.warning("重试失败：未找到任务。")

