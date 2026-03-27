from __future__ import annotations

from typing import Any

from qfrf.panel.components.analysis_workspace import (
    render_analysis_context_strip,
    render_analysis_toolbar_strip,
    render_analysis_workspace_shell,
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
    select_options = ["(未选择)"] + [str(x) for x in options]
    selected_label = str(selected_result_id) if selected_result_id in options else "(未选择)"
    detail_select = st.selectbox(
        "点击行进入详情（兼容模式）",
        options=select_options,
        index=select_options.index(selected_label) if selected_label in select_options else 0,
    )
    detail_result_id = str(detail_select) if str(detail_select) != "(未选择)" else ""
    if detail_result_id:
        if str(st.query_params.get("result_id", "")) != str(detail_result_id):
            st.query_params["result_id"] = str(detail_result_id)
    elif "result_id" in st.query_params:
        del st.query_params["result_id"]

    compare_default: list[str] = []
    selected_compare_ids = toolbar3.multiselect(
        "勾选对比结果（2-6）",
        options=options,
        default=[x for x in compare_default if x in options],
    )
    normalized_compare_ids, compare_truncated = normalize_compare_queue(
        compare_queue_ids=[str(x) for x in selected_compare_ids],
        available_result_ids=[str(x) for x in options],
        max_size=6,
    )
    if "analysis_compare_open" not in st.session_state:
        st.session_state["analysis_compare_open"] = False
    if toolbar3.button("打开对比 Drawer"):
        st.session_state["analysis_compare_open"] = True
    mode, effective_compare_ids = resolve_analysis_workspace_mode(
        selected_result_id=detail_result_id,
        compare_queue_ids=[str(x) for x in selected_compare_ids],
        available_result_ids=[str(x) for x in options],
        has_missing_state=bool(query_result_id and str(query_result_id) not in set(options)),
    )
    toolbar3.markdown(f"已选 {len(effective_compare_ids)} 个")
    if compare_truncated:
        st.warning("最多比较 6 个结果，队列已按前 6 个标记。")

    compare_open = bool(st.session_state.get("analysis_compare_open", False))
    def _render_left(_col: Any) -> None:
        st.markdown("#### 结果流")
        stream_df = build_result_stream_view(
            table_df=table_op_df,
            selected_result_id=detail_result_id,
            compare_queue_ids=normalized_compare_ids,
        )
        display_cols = [
            "factor_name",
            "label_name",
            "date_range",
            "ic_ir",
            "mean_ic",
            "spread_ir",
            "avg_daily_coverage",
            "valid_days",
        ]
        display_cols = [c for c in display_cols if c in set(stream_df.columns)]
        st.dataframe(format_dataframe_for_display(stream_df[display_cols]), use_container_width=True, hide_index=True)

    def _render_right(_col: Any) -> None:
        st.markdown("#### 分析画布")
        if mode == "compare" or compare_open:
            render_compare_drawer(
                st=st,
                selected_result_ids=[str(x) for x in selected_compare_ids],
                result_row_map=row_map,
                load_detail_artifacts=load_detail_artifacts,
                build_comparison_summary=build_comparison_summary,
                build_metric_wide_dataframe=build_metric_wide_dataframe,
                build_quantile_returns_chart_df=build_quantile_returns_chart_df,
            )
            if st.button("关闭对比 Drawer"):
                st.session_state["analysis_compare_open"] = False
            if mode == "detail":
                render_detail_page(
                    st_module=st,
                    index=index,
                    selected_record=row_map.get(str(detail_result_id)),
                    all_rows=all_rows,
                    api=api,
                )
            return
        if mode == "missing":
            st.warning("缺失状态: 资源不存在或结果不可用。")
            st.caption("请调整筛选参数，或到任务中心创建评估任务。")
            return
        if mode == "preload":
            filter_summary = f"factors={len(selected_factors) or 'all'}, labels={len(selected_labels) or 'all'}, sort={sort_by}"
            render_candidate_pool_preload_canvas(
                st_module=st,
                table_df=table_op_df,
                filter_summary=filter_summary,
                pd_module=pd,
            )
            return
        if mode == "detail":
            render_detail_page(
                st_module=st,
                index=index,
                selected_record=row_map.get(str(detail_result_id)),
                all_rows=all_rows,
                api=api,
            )

    render_analysis_workspace_shell(st_module=st, render_left=_render_left, render_right=_render_right)
