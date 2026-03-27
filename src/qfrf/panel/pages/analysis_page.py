from __future__ import annotations

from typing import Any
from urllib.parse import quote

from qfrf.panel.components.analysis_workspace import (
    render_analysis_context_strip,
    render_analysis_toolbar_strip,
)
from qfrf.panel.components.compare_drawer import render_compare_drawer
from qfrf.panel.components.preload_canvas import render_candidate_pool_preload_canvas
from qfrf.panel.components.result_stream import build_result_stream_view, normalize_compare_queue


def resolve_analysis_workspace_mode(
    *,
    selected_result_id: str | None,
    compare_queue_ids: list[str],
    available_result_ids: list[str],
    has_missing_state: bool = False,
) -> tuple[str, list[str]]:
    available = {str(x) for x in available_result_ids if str(x)}
    seen: set[str] = set()
    effective_compare: list[str] = []
    for rid in compare_queue_ids:
        key = str(rid or "").strip()
        if not key or key in seen or key not in available:
            continue
        seen.add(key)
        effective_compare.append(key)
    if len(effective_compare) >= 2:
        return "compare", effective_compare
    selected = str(selected_result_id or "").strip()
    if selected and selected in available:
        return "detail", effective_compare
    if has_missing_state:
        return "missing", effective_compare
    return "preload", effective_compare


def render_analysis_page_shell(*, st_module: Any) -> None:
    st_module.subheader("因子分析")
    st_module.caption("首屏仅用于筛选结果、排序结果、勾选结果和进入详情分析。")


def _safe_text_input(st: Any, label: str, value: str = "") -> str:
    fn = getattr(st, "text_input", None)
    if callable(fn):
        return str(fn(label, value=value) or "")
    return str(value or "")


def _safe_button(st: Any, label: str, *, key: str | None = None, help_text: str | None = None) -> bool:
    fn = getattr(st, "button", None)
    if not callable(fn):
        return False
    try:
        return bool(fn(label, key=key, help=help_text))
    except TypeError:
        return bool(fn(label))


def _safe_data_editor(
    st: Any,
    data: Any,
    *,
    key: str,
    column_config: dict[str, Any] | None = None,
    disabled: list[str] | None = None,
) -> Any | None:
    fn = getattr(st, "data_editor", None)
    if not callable(fn):
        return None
    kwargs: dict[str, Any] = {
        "key": key,
        "use_container_width": True,
        "hide_index": True,
    }
    if column_config is not None:
        kwargs["column_config"] = column_config
    if disabled is not None:
        kwargs["disabled"] = disabled
    try:
        return fn(data, **kwargs)
    except TypeError:
        return fn(data)


def _build_table_view(*, table_df: Any, pd: Any) -> tuple[Any, Any]:
    if table_df.empty:
        return table_df, table_df
    work = table_df.copy()
    work["date_range"] = work["start_date"].astype(str) + "~" + work["end_date"].astype(str)
    ordered = [
        "result_id",
        "factor_name",
        "label_name",
        "date_range",
        "ic_ir",
        "mean_ic",
        "spread_ir",
        "avg_daily_coverage",
        "valid_days",
        "n_quantiles",
        "generated_at",
    ]
    existing = [c for c in ordered if c in set(work.columns)]
    table_op_df = work[existing].copy()
    table_show_df = table_op_df[
        [
            "result_id",
            "factor_name",
            "label_name",
            "date_range",
            "ic_ir",
            "mean_ic",
            "spread_ir",
            "avg_daily_coverage",
            "valid_days",
        ]
    ].copy()
    for col in ["ic_ir", "mean_ic", "spread_ir", "avg_daily_coverage"]:
        if col in set(table_show_df.columns):
            table_show_df[col] = pd.to_numeric(table_show_df[col], errors="coerce")
    if "valid_days" in set(table_show_df.columns):
        table_show_df["valid_days"] = pd.to_numeric(table_show_df["valid_days"], errors="coerce").astype("Int64")
    return table_show_df, table_op_df


def _default_detail_result_id(*, table_op_df: Any, pd: Any) -> str:
    if getattr(table_op_df, "empty", True):
        return ""
    ranked = table_op_df.copy()
    if "ic_ir" in set(ranked.columns):
        ranked["__ic_ir_sort"] = pd.to_numeric(ranked["ic_ir"], errors="coerce")
        sort_cols = ["__ic_ir_sort"]
        ascending = [False]
        if "generated_at" in set(ranked.columns):
            sort_cols.append("generated_at")
            ascending.append(False)
        ranked = ranked.sort_values(sort_cols, ascending=ascending, na_position="last")
    top_id = str(ranked.iloc[0].get("result_id", "")).strip()
    return top_id


def _analysis_compare_queue(st: Any) -> list[str]:
    raw = st.session_state.get("analysis_compare_queue_ids", [])
    if not isinstance(raw, list):
        return []
    return [str(x) for x in raw if str(x)]


def _set_analysis_compare_queue(st: Any, queue_ids: list[str]) -> None:
    st.session_state["analysis_compare_queue_ids"] = [str(x) for x in queue_ids if str(x)]


def _toggle_compare_result(*, st: Any, result_id: str, available_result_ids: list[str]) -> tuple[list[str], bool]:
    queue_ids = _analysis_compare_queue(st)
    rid = str(result_id or "").strip()
    if not rid:
        return queue_ids, False
    if rid in queue_ids:
        queue_ids = [x for x in queue_ids if x != rid]
        _set_analysis_compare_queue(st, queue_ids)
        return queue_ids, False
    next_queue = queue_ids + [rid]
    normalized, truncated = normalize_compare_queue(
        compare_queue_ids=next_queue,
        available_result_ids=available_result_ids,
        max_size=6,
    )
    _set_analysis_compare_queue(st, normalized)
    return normalized, truncated


def _render_result_stream_panel(
    *,
    container: Any,
    table_show_df: Any,
    table_op_df: Any,
    detail_result_id: str,
    compare_queue_ids: list[str],
    format_dataframe_for_display: Any,
    build_result_stream_view: Any,
    op_rows: list[dict[str, Any]],
    option_ids: list[str],
    on_toggle_compare: Any,
    on_apply_compare_selection: Any,
) -> None:
    container.markdown("#### 结果流")
    stream_df = build_result_stream_view(
        table_df=table_op_df,
        selected_result_id=detail_result_id,
        compare_queue_ids=compare_queue_ids,
    )
    compare_set = set(compare_queue_ids)
    compare_flags = [str(rid) in compare_set for rid in stream_df["result_id"].astype(str).tolist()]
    editor_df = table_show_df.copy()
    editor_df.insert(0, "", compare_flags)
    editor_result = None
    column_cfg_ns = getattr(container, "column_config", None)
    checkbox_config = None
    link_config = None
    if column_cfg_ns is not None and hasattr(column_cfg_ns, "CheckboxColumn"):
        try:
            checkbox_config = column_cfg_ns.CheckboxColumn("", help="加入或取消对比")
        except TypeError:
            checkbox_config = column_cfg_ns.CheckboxColumn("")
    if column_cfg_ns is not None and hasattr(column_cfg_ns, "LinkColumn"):
        try:
            link_config = column_cfg_ns.LinkColumn(
                "result_id",
                help="点击定位到详情分析",
                display_text=r".*result_id=([^#&]+).*",
            )
        except TypeError:
            try:
                link_config = column_cfg_ns.LinkColumn("result_id")
            except TypeError:
                link_config = None
    editor_source_df = editor_df.copy()
    if link_config is not None and "result_id" in set(editor_source_df.columns):
        editor_source_df["result_id"] = editor_source_df["result_id"].map(
            lambda rid: f"?page=%E5%9B%A0%E5%AD%90%E5%88%86%E6%9E%90&result_id={quote(str(rid))}#detail-analysis"
            if str(rid)
            else ""
        )
    editor_result = _safe_data_editor(
        container,
        editor_source_df,
        key="analysis_compare_editor",
        column_config=(
            {
                **({"": checkbox_config} if checkbox_config is not None else {}),
                **({"result_id": link_config} if link_config is not None else {}),
            }
            or None
        ),
        disabled=list(editor_df.columns[1:]),
    )
    if editor_result is not None:
        edited_df = editor_result.copy() if hasattr(editor_result, "copy") else editor_df.copy()
        selected_compare_ids = [
            str(rid)
            for rid, flag in zip(stream_df["result_id"].astype(str).tolist(), edited_df.iloc[:, 0].tolist())
            if bool(flag)
        ]
        normalized_ids, queue_truncated = on_apply_compare_selection(selected_compare_ids)
        if queue_truncated:
            container.warning("最多支持勾选 6 个结果，已按前 6 个处理。")
        return
    button_col, table_col = container.columns([1, 11])
    display_rows = stream_df.to_dict(orient="records")
    for row in display_rows:
        rid = str(row.get("result_id", ""))
        in_compare = rid in compare_set
        action_label = "■" if in_compare else "□"
        if _safe_button(
            button_col,
            action_label,
            key=f"compare_toggle:{rid}",
            help_text=f"{'取消对比' if in_compare else '加入对比'} {rid}",
        ):
            next_queue, queue_truncated = on_toggle_compare(rid)
            compare_set = set(next_queue)
            if queue_truncated:
                container.warning("最多支持勾选 6 个结果，已按前 6 个处理。")
    fallback_table_df = table_show_df.drop(columns=["result_id"], errors="ignore")
    table_col.dataframe(format_dataframe_for_display(fallback_table_df.copy()), use_container_width=True, hide_index=True)


def _render_analysis_canvas_panel(
    *,
    container: Any,
    mode: str,
    compare_open: bool,
    compare_ids: list[str],
    row_map: dict[str, dict[str, object]],
    load_detail_artifacts: Any,
    build_comparison_summary: Any,
    build_metric_wide_dataframe: Any,
    build_quantile_returns_chart_df: Any,
    render_detail_page: Any,
    detail_kwargs: dict[str, Any],
    render_candidate_pool_preload_canvas: Any,
    preload_kwargs: dict[str, Any],
) -> None:
    container.markdown("#### 分析画布")
    if mode == "compare" or compare_open:
        render_compare_drawer(
            st=container,
            selected_result_ids=[str(x) for x in compare_ids],
            result_row_map=row_map,
            load_detail_artifacts=load_detail_artifacts,
            build_comparison_summary=build_comparison_summary,
            build_metric_wide_dataframe=build_metric_wide_dataframe,
            build_quantile_returns_chart_df=build_quantile_returns_chart_df,
        )
        if container.button("关闭对比画布"):
            session_state = getattr(container, "session_state", None)
            if isinstance(session_state, dict):
                session_state["analysis_compare_open"] = False
        if mode == "detail":
            render_detail_page(**detail_kwargs)
        return
    if mode == "missing":
        container.warning("缺失状态: 资源不存在或结果不可用。")
        container.caption("请调整筛选参数，或到任务中心创建评估任务。")
        return
    if mode == "preload":
        render_candidate_pool_preload_canvas(**preload_kwargs)
        return
    if mode == "detail":
        render_detail_page(**detail_kwargs)


def render_analysis_page(*, st_module: Any, index: dict[str, object], task_center: Any, artifacts_root: str, api: Any) -> None:
    del task_center, artifacts_root
    st = st_module
    render_analysis_page_shell(st_module=st)

    SORTABLE_METRICS = api.SORTABLE_METRICS
    _query_param_result_id = api._query_param_result_id
    _sync_overview_query_params = api._sync_overview_query_params
    build_comparison_summary = api.build_comparison_summary
    build_metric_wide_dataframe = api.build_metric_wide_dataframe
    build_overview_dataframe = api.build_overview_dataframe
    build_quantile_returns_chart_df = api.build_quantile_returns_chart_df
    filter_and_sort_overview = api.filter_and_sort_overview
    format_dataframe_for_display = api.format_dataframe_for_display
    latest_factor_results = api.latest_factor_results
    load_detail_artifacts = api.load_detail_artifacts
    pd = api.pd
    read_overview_state_from_query = api.read_overview_state_from_query
    resolve_selected_result_id = api.resolve_selected_result_id
    render_detail_page = api.render_detail_page

    latest_rows = [r for r in latest_factor_results(index) if isinstance(r, dict)]
    all_rows = [r for r in index.get("factor_results", []) if isinstance(r, dict)]
    if not latest_rows:
        st.info("未发现可用 factor_result。")
        return
    base_df = build_overview_dataframe(latest_rows)
    if base_df.empty:
        st.info("未发现可用 factor_result。")
        return

    query_state = read_overview_state_from_query(st.query_params)
    sort_by_default = query_state["sort_by"] if query_state["sort_by"] in SORTABLE_METRICS else "ic_ir"
    min_start = pd.to_datetime(base_df["start_date"], errors="coerce").min()
    max_end = pd.to_datetime(base_df["end_date"], errors="coerce").max()
    default_start = query_state.get("date_start")
    default_end = query_state.get("date_end")
    if default_start and default_end:
        start_ts = pd.to_datetime(default_start, errors="coerce")
        end_ts = pd.to_datetime(default_end, errors="coerce")
        date_default = (
            (start_ts.date(), end_ts.date())
            if pd.notna(start_ts) and pd.notna(end_ts)
            else ((min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ())
        )
    else:
        date_default = (min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ()
    date_range_text = f"{date_default[0]}~{date_default[1]}" if isinstance(date_default, tuple) and len(date_default) == 2 else "-"
    render_analysis_context_strip(
        st_module=st,
        date_range_text=str(date_range_text),
        candidate_count=int(len(base_df)),
        index_time_text=str(index.get("generated_at_utc", "")),
        view_summary=f"{sort_by_default} desc",
    )
    render_analysis_toolbar_strip(st_module=st)

    factor_options = sorted({str(x) for x in base_df["factor_name"].dropna().astype(str).tolist()})
    label_options = sorted({str(x) for x in base_df["label_name"].dropna().astype(str).tolist()})

    # Minimal first-screen filters: date range, factor, label.
    f1, f2, f3 = st.columns(3)
    date_range = f1.date_input("时间区间", value=date_default)
    selected_factors = f2.multiselect("因子", options=factor_options, default=[x for x in query_state["factors"] if x in factor_options])
    selected_labels = f3.multiselect("label", options=label_options, default=[x for x in query_state["labels"] if x in label_options])
    date_start = None
    date_end = None
    if isinstance(date_range, tuple) and len(date_range) == 2:
        date_start = str(date_range[0])
        date_end = str(date_range[1])

    # Table toolbar: search, selected count, compare trigger, advanced filters.
    toolbar1, toolbar2, toolbar3 = st.columns(3)
    search_term = _safe_text_input(toolbar1, "搜索", value=str(st.query_params.get("search", "")))
    sort_by = toolbar2.selectbox("排序指标", options=SORTABLE_METRICS, index=SORTABLE_METRICS.index(sort_by_default))
    if search_term:
        st.query_params["search"] = search_term
    elif "search" in st.query_params:
        del st.query_params["search"]

    with st.expander("高级筛选（漏斗）", expanded=False):
        a1, a2, a3 = st.columns(3)
        mode_options = ["gray", "hide", "only_low"]
        mode_default = query_state["low_coverage_mode"] if query_state["low_coverage_mode"] in mode_options else "gray"
        low_coverage_mode = a1.selectbox(
            "低覆盖率处理",
            options=mode_options,
            format_func=lambda x: {"gray": "灰显", "hide": "过滤掉", "only_low": "仅低覆盖"}[x],
            index=mode_options.index(mode_default),
        )
        min_coverage = float(
            a2.number_input("Coverage阈值", min_value=0.0, max_value=1.0, value=float(query_state["min_coverage"]), step=0.05)
        )
        min_valid_days = int(a3.number_input("最小有效天数", min_value=0, value=int(query_state["min_valid_days"]), step=1))

    _sync_overview_query_params(
        {
            "sort_by": sort_by,
            "low_coverage_mode": low_coverage_mode,
            "min_coverage": float(min_coverage),
            "min_valid_days": int(min_valid_days),
            "factors": [str(x) for x in selected_factors],
            "labels": [str(x) for x in selected_labels],
            "quantiles": [],
            "date_start": date_start,
            "date_end": date_end,
        }
    )

    table_df = filter_and_sort_overview(
        base_df,
        sort_by=sort_by,
        factor_names=[str(x) for x in selected_factors],
        label_names=[str(x) for x in selected_labels],
        quantiles=[],
        date_start=date_start,
        date_end=date_end,
        min_coverage=float(min_coverage),
        min_valid_days=int(min_valid_days),
        low_coverage_mode=low_coverage_mode,
    )

    if search_term:
        s = str(search_term).strip().lower()
        if s:
            mask = (
                table_df["factor_name"].astype(str).str.lower().str.contains(s)
                | table_df["label_name"].astype(str).str.lower().str.contains(s)
                | table_df["result_id"].astype(str).str.lower().str.contains(s)
            )
            table_df = table_df[mask].reset_index(drop=True)

    table_show_df, table_op_df = _build_table_view(table_df=table_df, pd=pd)
    if table_show_df.empty:
        st.info("当前筛选下无可用结果。")
        return

    op_rows = table_op_df.to_dict(orient="records")
    latest_full_row_map = {str(r.get("result_id", "")): r for r in latest_rows if str(r.get("result_id", ""))}
    row_map = {str(r.get("result_id", "")): latest_full_row_map.get(str(r.get("result_id", "")), r) for r in op_rows if str(r.get("result_id", ""))}
    latest_scope = [dict(r) for r in op_rows]
    query_result_id = _query_param_result_id()
    selected_result_id, options = resolve_selected_result_id(
        query_result_id=query_result_id,
        latest_rows=latest_scope,
        all_rows=latest_scope,
    )
    option_ids = [str(x) for x in options]
    option_id_set = set(option_ids)
    has_missing_state = bool(query_result_id and str(query_result_id) not in option_id_set)
    if str(selected_result_id or "").strip() in option_id_set:
        detail_result_id = str(selected_result_id)
    else:
        detail_result_id = _default_detail_result_id(table_op_df=table_op_df, pd=pd)
    if detail_result_id:
        if str(st.query_params.get("result_id", "")) != str(detail_result_id):
            st.query_params["result_id"] = str(detail_result_id)
    elif "result_id" in st.query_params:
        del st.query_params["result_id"]

    normalized_compare_ids, compare_truncated = normalize_compare_queue(
        compare_queue_ids=_analysis_compare_queue(st),
        available_result_ids=option_ids,
        max_size=6,
    )
    _set_analysis_compare_queue(st, normalized_compare_ids)
    toolbar3.markdown(f"对比队列: {len(normalized_compare_ids)}/6")
    if toolbar3.button("打开对比画布"):
        st.session_state["analysis_compare_open"] = True
    normalized_compare_ids, compare_truncated = normalize_compare_queue(
        compare_queue_ids=normalized_compare_ids,
        available_result_ids=option_ids,
        max_size=6,
    )
    if "analysis_compare_open" not in st.session_state:
        st.session_state["analysis_compare_open"] = False
    mode, effective_compare_ids = resolve_analysis_workspace_mode(
        selected_result_id=detail_result_id,
        compare_queue_ids=normalized_compare_ids,
        available_result_ids=option_ids,
        has_missing_state=has_missing_state,
    )
    toolbar3.markdown(f"已选 {len(effective_compare_ids)} 个")
    if compare_truncated:
        st.warning("最多支持勾选 6 个结果，已按前 6 个处理。")

    def _on_toggle_compare(rid: str) -> tuple[list[str], bool]:
        next_queue, queue_truncated = _toggle_compare_result(
            st=st,
            result_id=rid,
            available_result_ids=option_ids,
        )
        normalized_compare_ids[:] = next_queue
        if len(next_queue) >= 2:
            st.session_state["analysis_compare_open"] = True
        return next_queue, queue_truncated

    def _apply_compare_selection(selected_ids: list[str]) -> tuple[list[str], bool]:
        next_queue, queue_truncated = normalize_compare_queue(
            compare_queue_ids=[str(x) for x in selected_ids],
            available_result_ids=option_ids,
            max_size=6,
        )
        _set_analysis_compare_queue(st, next_queue)
        normalized_compare_ids[:] = next_queue
        if len(next_queue) >= 2:
            st.session_state["analysis_compare_open"] = True
        return next_queue, queue_truncated

    _render_result_stream_panel(
        container=st,
        table_show_df=table_show_df,
        table_op_df=table_op_df,
        detail_result_id=detail_result_id,
        compare_queue_ids=normalized_compare_ids,
        format_dataframe_for_display=format_dataframe_for_display,
        build_result_stream_view=build_result_stream_view,
        op_rows=op_rows,
        option_ids=option_ids,
        on_toggle_compare=_on_toggle_compare,
        on_apply_compare_selection=_apply_compare_selection,
    )

    latest_compare_ids, _ = normalize_compare_queue(
        compare_queue_ids=_analysis_compare_queue(st),
        available_result_ids=option_ids,
        max_size=6,
    )
    mode_now, _ = resolve_analysis_workspace_mode(
        selected_result_id=detail_result_id,
        compare_queue_ids=latest_compare_ids,
        available_result_ids=option_ids,
        has_missing_state=has_missing_state,
    )
    compare_open = bool(st.session_state.get("analysis_compare_open", False))
    filter_summary = f"factors={len(selected_factors) or 'all'}, labels={len(selected_labels) or 'all'}, sort={sort_by}"
    _render_analysis_canvas_panel(
        container=st,
        mode=mode_now,
        compare_open=compare_open,
        compare_ids=latest_compare_ids,
        row_map=row_map,
        load_detail_artifacts=load_detail_artifacts,
        build_comparison_summary=build_comparison_summary,
        build_metric_wide_dataframe=build_metric_wide_dataframe,
        build_quantile_returns_chart_df=build_quantile_returns_chart_df,
        render_detail_page=render_detail_page,
        detail_kwargs={
            "st_module": st,
            "state_module": st,
            "index": index,
            "selected_record": row_map.get(str(detail_result_id)),
            "all_rows": all_rows,
            "api": api,
        },
        render_candidate_pool_preload_canvas=render_candidate_pool_preload_canvas,
        preload_kwargs={
            "st_module": st,
            "table_df": table_op_df,
            "filter_summary": filter_summary,
            "pd_module": pd,
        },
    )
