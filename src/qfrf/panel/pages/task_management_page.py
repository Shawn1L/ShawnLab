from __future__ import annotations

from typing import Any

import pandas as pd


class _NoopContext:
    def __enter__(self) -> "_NoopContext":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def _qp_get(query_params: Any, key: str) -> str:
    value = query_params.get(key)
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return str(value or "")


def _safe_int(value: object, default: int, minimum: int = 1) -> int:
    num = pd.to_numeric(value, errors="coerce")
    if pd.isna(num):
        return int(max(minimum, int(default)))
    try:
        out = int(num)
    except Exception:
        return int(max(minimum, int(default)))
    return int(max(minimum, out))


def _safe_date_text(value: str) -> str:
    ts = pd.to_datetime(str(value or ""), errors="coerce")
    if pd.isna(ts):
        return ""
    return str(pd.Timestamp(ts).date())


def _safe_date_tuple(*, start_text: str, end_text: str, fallback_start: str, fallback_end: str) -> tuple[object, object]:
    start_raw = _safe_date_text(start_text) or _safe_date_text(fallback_start)
    end_raw = _safe_date_text(end_text) or _safe_date_text(fallback_end)
    start_ts = pd.to_datetime(start_raw, errors="coerce")
    end_ts = pd.to_datetime(end_raw, errors="coerce")
    if pd.isna(start_ts) and pd.isna(end_ts):
        today = pd.Timestamp.today().date()
        return today, today
    if pd.isna(start_ts):
        start_ts = end_ts
    if pd.isna(end_ts):
        end_ts = start_ts
    if pd.isna(start_ts) or pd.isna(end_ts):
        today = pd.Timestamp.today().date()
        return today, today
    return pd.Timestamp(start_ts).date(), pd.Timestamp(end_ts).date()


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
        if api is None:
            st_module.info("新建任务表单能力未加载。")
            return
        query_params = getattr(st_module, "query_params", {})
        prefill_factor = _qp_get(query_params, "task_factor_name")
        prefill_label = _qp_get(query_params, "task_label_name")
        prefill_start = _safe_date_text(_qp_get(query_params, "task_start_date"))
        prefill_end = _safe_date_text(_qp_get(query_params, "task_end_date"))
        prefill_quantiles_raw = _qp_get(query_params, "task_n_quantiles").strip()
        prefill_quantiles = _safe_int(prefill_quantiles_raw, default=10, minimum=2)
        prefill_source = _qp_get(query_params, "task_source")
        has_prefill = any([prefill_factor, prefill_label, prefill_start, prefill_end, prefill_quantiles_raw, prefill_source])
        if has_prefill:
            source_text = prefill_source or "query_params"
            st_module.info(
                "来源上下文已带入，可确认后创建任务。"
                f" source={source_text} | factor={prefill_factor or '-'} | label={prefill_label or '-'}"
            )

        build_task_param_context = getattr(api, "build_task_param_context", None)
        validate_task_params = getattr(api, "validate_task_params", None)
        submit_single_eval_task = getattr(api, "_submit_single_eval_task", None)
        context: dict[str, object] = {}
        if callable(build_task_param_context):
            context = build_task_param_context(
                preferred_start_date=prefill_start or None,
                preferred_end_date=prefill_end or None,
            )
        default_start = str(context.get("default_start_date", "")) if isinstance(context, dict) else ""
        default_end = str(context.get("default_end_date", "")) if isinstance(context, dict) else ""
        default_quantiles = _safe_int(
            (context.get("default_n_quantiles", 10) if isinstance(context, dict) else 10),
            default=10,
            minimum=2,
        )

        factor_options = sorted({str(x) for x in context.get("available_factors", []) if str(x)}) if isinstance(context, dict) else []
        label_options = sorted({str(x) for x in context.get("available_labels", []) if str(x)}) if isinstance(context, dict) else []
        if prefill_factor and prefill_factor not in factor_options:
            factor_options = [prefill_factor] + factor_options
        if prefill_label and prefill_label not in label_options:
            label_options = [prefill_label] + label_options
        if not factor_options:
            factor_options = [prefill_factor] if prefill_factor else []
        if not label_options:
            label_options = [prefill_label] if prefill_label else []
        if not factor_options or not label_options:
            st_module.warning("任务参数资源不可用，请先检查因子/标签数据资源。")
            return

        factor_index = factor_options.index(prefill_factor) if prefill_factor in factor_options else 0
        label_index = label_options.index(prefill_label) if prefill_label in label_options else 0
        factor_name = st_module.selectbox("任务参数: 因子", options=factor_options, index=factor_index)
        label_name = st_module.selectbox("任务参数: label", options=label_options, index=label_index)
        date_default = _safe_date_tuple(
            start_text=prefill_start,
            end_text=prefill_end,
            fallback_start=default_start,
            fallback_end=default_end,
        )
        date_value = st_module.date_input("任务参数: 时间区间", value=date_default)
        if isinstance(date_value, tuple) and len(date_value) == 2:
            start_date = str(date_value[0])
            end_date = str(date_value[1])
        else:
            start_date = str(date_default[0])
            end_date = str(date_default[1])
        n_quantiles = _safe_int(
            st_module.number_input(
                "任务参数: 分组数",
                min_value=2,
                max_value=50,
                value=int(prefill_quantiles if prefill_quantiles else default_quantiles),
                step=1,
            ),
            default=int(default_quantiles),
            minimum=2,
        )

        if st_module.button("创建单因子评估任务"):
            errors: list[str] = []
            if callable(validate_task_params):
                errors = validate_task_params(
                    context if isinstance(context, dict) else {},
                    factor_name=str(factor_name),
                    label_name=str(label_name),
                    start_date=str(start_date),
                    end_date=str(end_date),
                    n_quantiles=int(n_quantiles),
                )
            if errors:
                st_module.warning("参数校验失败: " + "；".join([str(x) for x in errors[:3]]))
                return
            if not callable(submit_single_eval_task):
                st_module.warning("任务提交能力未加载。")
                return
            task, reused = submit_single_eval_task(
                center,
                factor_name=str(factor_name),
                label_name=str(label_name),
                start_date=str(start_date),
                end_date=str(end_date),
                n_quantiles=int(n_quantiles),
                artifacts_root=str(artifacts_root),
            )
            if reused == "running":
                st_module.info(f"命中运行中任务，已复用: {task.get('task_id')}")
            elif reused == "success":
                st_module.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
            else:
                st_module.info(f"已创建评估任务: {task.get('task_id')}")
            center.tick()
            task_id = str(task.get("task_id", ""))
            if task_id:
                st_module.query_params["task_id"] = task_id
