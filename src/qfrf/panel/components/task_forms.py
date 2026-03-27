from __future__ import annotations

from typing import Any

import pandas as pd

_TASK_TYPE_SELECTBOX_KEY = "task_create_type_selectbox"


def _qp_get(query_params: Any, key: str) -> str:
    if not hasattr(query_params, "get"):
        return ""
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


def _selectbox_with_optional_key(*, st_module: Any, label: str, options: list[str], index: int, key: str) -> str:
    try:
        return str(st_module.selectbox(label, options=options, index=index, key=key))
    except TypeError:
        return str(st_module.selectbox(label, options=options, index=index))


def _notify_task_submission(
    *,
    st_module: Any,
    state_module: Any | None,
    center: Any,
    task: dict[str, object],
    reused: str | None,
    created_message: str,
) -> None:
    if reused == "running":
        st_module.info(f"命中运行中任务，已复用: {task.get('task_id')}")
    elif reused == "success":
        st_module.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
    else:
        st_module.info(f"{created_message}: {task.get('task_id')}")
    center.tick()
    task_id = str(task.get("task_id", ""))
    state_query_params = getattr(state_module if state_module is not None else st_module, "query_params", {})
    if task_id and hasattr(state_query_params, "__setitem__"):
        state_query_params["task_id"] = task_id


def _render_single_eval_form(
    *,
    st_module: Any,
    state_module: Any | None,
    center: Any,
    context: dict[str, object],
    prefill_factor: str,
    prefill_label: str,
    prefill_start: str,
    prefill_end: str,
    prefill_quantiles: int,
    default_start: str,
    default_end: str,
    default_quantiles: int,
    validate_task_params: Any,
    submit_single_eval_task: Any,
    artifacts_root: str,
) -> None:
    factor_options = sorted({str(x) for x in context.get("available_factors", []) if str(x)})
    label_options = sorted({str(x) for x in context.get("available_labels", []) if str(x)})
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

    if not st_module.button("创建单因子评估任务"):
        return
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
    _notify_task_submission(
        st_module=st_module,
        state_module=state_module,
        center=center,
        task=task,
        reused=reused,
        created_message="已创建评估任务",
    )


def _render_batch_eval_form(
    *,
    st_module: Any,
    state_module: Any | None,
    center: Any,
    context: dict[str, object],
    prefill_factor: str,
    prefill_label: str,
    prefill_start: str,
    prefill_end: str,
    prefill_quantiles: int,
    default_start: str,
    default_end: str,
    default_quantiles: int,
    validate_task_params: Any,
    submit_batch_eval_task: Any,
    artifacts_root: str,
) -> None:
    factor_options = sorted({str(x) for x in context.get("available_factors", []) if str(x)})
    label_options = sorted({str(x) for x in context.get("available_labels", []) if str(x)})
    if prefill_factor and prefill_factor not in factor_options:
        factor_options = [prefill_factor] + factor_options
    if prefill_label and prefill_label not in label_options:
        label_options = [prefill_label] + label_options
    if not factor_options or not label_options:
        st_module.warning("任务参数资源不可用，请先检查因子/标签数据资源。")
        return

    default_factors = [prefill_factor] if prefill_factor and prefill_factor in factor_options else factor_options[: min(3, len(factor_options))]
    selected_factors = st_module.multiselect("批量任务参数: 因子", options=factor_options, default=default_factors)
    label_index = label_options.index(prefill_label) if prefill_label in label_options else 0
    label_name = st_module.selectbox("批量任务参数: label", options=label_options, index=label_index)
    date_default = _safe_date_tuple(
        start_text=prefill_start,
        end_text=prefill_end,
        fallback_start=default_start,
        fallback_end=default_end,
    )
    date_value = st_module.date_input("批量任务参数: 时间区间", value=date_default)
    if isinstance(date_value, tuple) and len(date_value) == 2:
        start_date = str(date_value[0])
        end_date = str(date_value[1])
    else:
        start_date = str(date_default[0])
        end_date = str(date_default[1])
    n_quantiles = _safe_int(
        st_module.number_input(
            "批量任务参数: 分组数",
            min_value=2,
            max_value=50,
            value=int(prefill_quantiles if prefill_quantiles else default_quantiles),
            step=1,
        ),
        default=int(default_quantiles),
        minimum=2,
    )

    if not st_module.button("创建批量评估任务"):
        return
    factors = [str(x) for x in selected_factors if str(x)]
    if not factors:
        st_module.warning("请至少选择 1 个因子。")
        return
    errors: list[str] = []
    if callable(validate_task_params):
        for factor_name in factors:
            item_errors = validate_task_params(
                context if isinstance(context, dict) else {},
                factor_name=str(factor_name),
                label_name=str(label_name),
                start_date=str(start_date),
                end_date=str(end_date),
                n_quantiles=int(n_quantiles),
            )
            if item_errors:
                errors.extend([f"{factor_name}: {str(x)}" for x in item_errors[:1]])
        if errors:
            st_module.warning("参数校验失败: " + "；".join([str(x) for x in errors[:3]]))
            return
    if not callable(submit_batch_eval_task):
        st_module.warning("批量任务提交能力未加载。")
        return
    task, reused = submit_batch_eval_task(
        center,
        factor_names=factors,
        label_name=str(label_name),
        start_date=str(start_date),
        end_date=str(end_date),
        n_quantiles=int(n_quantiles),
        artifacts_root=str(artifacts_root),
    )
    _notify_task_submission(
        st_module=st_module,
        state_module=state_module,
        center=center,
        task=task,
        reused=reused,
        created_message="已创建批量评估任务",
    )


def _render_coverage_form(
    *,
    st_module: Any,
    state_module: Any | None,
    center: Any,
    prefill_start: str,
    prefill_end: str,
    default_start: str,
    default_end: str,
    submit_coverage_task: Any,
    artifacts_root: str,
) -> None:
    date_default = _safe_date_tuple(
        start_text=prefill_start,
        end_text=prefill_end,
        fallback_start=default_start,
        fallback_end=default_end,
    )
    date_value = st_module.date_input("Coverage任务参数: 时间区间", value=date_default)
    if isinstance(date_value, tuple) and len(date_value) == 2:
        start_date = str(date_value[0])
        end_date = str(date_value[1])
    else:
        start_date = str(date_default[0])
        end_date = str(date_default[1])

    if not st_module.button("创建Coverage任务"):
        return
    if not callable(submit_coverage_task):
        st_module.warning("Coverage任务提交能力未加载。")
        return
    task, reused = submit_coverage_task(
        center,
        start_date=str(start_date),
        end_date=str(end_date),
        artifacts_root=str(artifacts_root),
    )
    _notify_task_submission(
        st_module=st_module,
        state_module=state_module,
        center=center,
        task=task,
        reused=reused,
        created_message="已创建Coverage任务",
    )


def render_task_creation_forms(
    *,
    st_module: Any,
    state_module: Any | None = None,
    center: Any,
    api: Any,
    artifacts_root: str,
) -> None:
    state = state_module if state_module is not None else st_module
    query_params = getattr(state, "query_params", {})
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
    submit_batch_eval_task = getattr(api, "_submit_batch_eval_task", None)
    submit_coverage_task = getattr(api, "_submit_coverage_task", None)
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

    task_type_label_map = {
        "single_eval": "单因子评估",
        "batch_eval": "批量评估",
        "coverage": "Coverage",
    }
    reverse_map = {v: k for k, v in task_type_label_map.items()}
    task_type_options = [task_type_label_map["single_eval"], task_type_label_map["batch_eval"], task_type_label_map["coverage"]]
    query_type = _qp_get(query_params, "task_create_type")
    task_type_key = query_type if query_type in set(task_type_label_map.keys()) else "single_eval"
    task_type_default = task_type_label_map.get(task_type_key, task_type_label_map["single_eval"])
    session_state = getattr(state, "session_state", None)
    if isinstance(session_state, dict):
        state_value = str(session_state.get(_TASK_TYPE_SELECTBOX_KEY, ""))
        if state_value in set(task_type_options):
            task_type_default = state_value

    # Card-style quick switcher (keeps selectbox for test-doubles/compatibility).
    card_cols = st_module.columns(3)
    card_items = [
        ("single_eval", "单因子评估", "单个因子 + 单个标签"),
        ("batch_eval", "批量评估", "多个因子 + 单个标签"),
        ("coverage", "Coverage", "覆盖率报告任务"),
    ]
    card_selected_key = task_type_key
    card_clicked = False
    for idx, (card_key, card_title, card_desc) in enumerate(card_items):
        card_cols[idx].markdown(f"**{card_title}**\n\n{card_desc}")
        if card_cols[idx].button(f"任务类型卡片: {card_title}"):
            card_clicked = True
            card_selected_key = str(card_key)
            if isinstance(session_state, dict):
                session_state[_TASK_TYPE_SELECTBOX_KEY] = task_type_label_map.get(card_selected_key, task_type_default)

    task_type_default = task_type_label_map.get(card_selected_key, task_type_default)
    selected_label = _selectbox_with_optional_key(
        st_module=st_module,
        label="任务类型",
        options=task_type_options,
        index=task_type_options.index(task_type_default) if task_type_default in task_type_options else 0,
        key=_TASK_TYPE_SELECTBOX_KEY,
    )
    selected_key = reverse_map.get(str(selected_label), "single_eval")
    if card_clicked and selected_key != card_selected_key:
        # Card click must win over stale widget state in sticky selectbox scenarios.
        selected_key = str(card_selected_key)
        selected_label = task_type_label_map.get(selected_key, selected_label)
        if isinstance(session_state, dict):
            session_state[_TASK_TYPE_SELECTBOX_KEY] = str(selected_label)

    if hasattr(query_params, "get") and str(query_params.get("task_create_type", "")) != str(selected_key):
        query_params["task_create_type"] = str(selected_key)

    if selected_key == "single_eval":
        _render_single_eval_form(
            st_module=st_module,
            state_module=state,
            center=center,
            context=context,
            prefill_factor=prefill_factor,
            prefill_label=prefill_label,
            prefill_start=prefill_start,
            prefill_end=prefill_end,
            prefill_quantiles=prefill_quantiles,
            default_start=default_start,
            default_end=default_end,
            default_quantiles=default_quantiles,
            validate_task_params=validate_task_params,
            submit_single_eval_task=submit_single_eval_task,
            artifacts_root=artifacts_root,
        )
        return
    if selected_key == "batch_eval":
        _render_batch_eval_form(
            st_module=st_module,
            state_module=state,
            center=center,
            context=context,
            prefill_factor=prefill_factor,
            prefill_label=prefill_label,
            prefill_start=prefill_start,
            prefill_end=prefill_end,
            prefill_quantiles=prefill_quantiles,
            default_start=default_start,
            default_end=default_end,
            default_quantiles=default_quantiles,
            validate_task_params=validate_task_params,
            submit_batch_eval_task=submit_batch_eval_task,
            artifacts_root=artifacts_root,
        )
        return
    _render_coverage_form(
        st_module=st_module,
        state_module=state,
        center=center,
        prefill_start=prefill_start,
        prefill_end=prefill_end,
        default_start=default_start,
        default_end=default_end,
        submit_coverage_task=submit_coverage_task,
        artifacts_root=artifacts_root,
    )
