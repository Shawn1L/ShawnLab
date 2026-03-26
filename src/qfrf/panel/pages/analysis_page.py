from __future__ import annotations

from typing import Any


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


def _render_compare_drawer(
    *,
    st: Any,
    pd: Any,
    selected_records: list[dict[str, object]],
    load_detail_artifacts: Any,
    build_comparison_summary: Any,
    build_metric_wide_dataframe: Any,
    build_quantile_returns_chart_df: Any,
    build_spread_chart_df: Any,
) -> None:
    st.markdown("### 对比 Drawer")
    if len(selected_records) < 2:
        st.info("请至少勾选 2 个结果。")
        return
    if len(selected_records) > 6:
        st.warning("最多支持勾选 6 个结果，已按前 6 个处理。")
        selected_records = selected_records[:6]

    summary_df = build_comparison_summary(selected_records)
    st.markdown("**核心指标对比**")
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    artifacts_by_id: dict[str, dict[str, Any]] = {}
    for rec in selected_records:
        rid = str(rec.get("result_id", ""))
        if rid:
            artifacts_by_id[rid] = load_detail_artifacts(rec)

    st.markdown("**Rolling IC**")
    rolling_wide = build_metric_wide_dataframe(
        selected_records,
        artifacts_by_id,
        metric_key="rolling_mean_ic",
    )
    if rolling_wide.empty or len(rolling_wide.columns) <= 1:
        st.info("Rolling IC 暂无可比较数据。")
    else:
        st.line_chart(rolling_wide.set_index("trade_date"))

    st.markdown("**Quantile Returns**")
    quantile_wide = pd.DataFrame(columns=["trade_date"])
    used_quantile_labels: set[str] = set()
    for rec in selected_records:
        rid = str(rec.get("result_id", ""))
        factor = str(rec.get("factor_name", ""))
        data = build_quantile_returns_chart_df(
            artifacts_by_id.get(rid, {}).get("daily_quantile_returns", pd.DataFrame())
        )
        if data.empty or "trade_date" not in set(data.columns):
            continue
        q_cols = [c for c in data.columns if str(c).startswith("Q")]
        if not q_cols:
            continue
        # Use top quantile as a lightweight comparison baseline for Phase 2.
        q_cols = sorted(q_cols, key=lambda x: int(str(x).replace("Q", "")))
        base_label = factor or rid or "result"
        col_label = str(base_label)
        if col_label in used_quantile_labels:
            suffix = rid[:6] if rid else str(len(used_quantile_labels) + 1)
            col_label = f"{base_label}#{suffix}"
        used_quantile_labels.add(col_label)
        series = data[["trade_date", q_cols[-1]]].copy().rename(columns={q_cols[-1]: col_label})
        if quantile_wide.empty:
            quantile_wide = series
        else:
            quantile_wide = quantile_wide.merge(series, on="trade_date", how="outer")
    if quantile_wide.empty or len(quantile_wide.columns) <= 1:
        st.info("Quantile Returns 暂无可比较数据。")
    else:
        st.line_chart(quantile_wide.set_index("trade_date"))

    st.markdown("**Spread**")
    spread_wide = build_metric_wide_dataframe(
        selected_records,
        artifacts_by_id,
        metric_key="spread_return",
    )
    if spread_wide.empty or len(spread_wide.columns) <= 1:
        st.info("Spread 暂无可比较数据。")
    else:
        st.line_chart(spread_wide.set_index("trade_date"))


def _render_lightweight_detail(
    *,
    st: Any,
    selected: dict[str, object] | None,
    load_detail_artifacts: Any,
    build_detail_context: Any,
    build_rolling_ic_chart_df: Any,
    build_quantile_returns_chart_df: Any,
    build_spread_chart_df: Any,
) -> None:
    if not isinstance(selected, dict):
        st.info("请先从结果表选择一个结果。")
        return

    context = build_detail_context(selected)
    st.markdown("### 详情分析")
    st.markdown(
        f"`{context.get('factor_name','')}` | "
        f"`{context.get('label_name','')}` | "
        f"`{context.get('start_date','')}~{context.get('end_date','')}` | "
        f"`q={selected.get('n_quantiles','')}`"
    )

    metrics = selected.get("summary_metrics", {})
    if not isinstance(metrics, dict):
        metrics = {}
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("IC IR", metrics.get("ic_ir", "-"))
    m2.metric("Mean IC", metrics.get("mean_ic", "-"))
    m3.metric("Spread IR", metrics.get("spread_ir", "-"))
    m4.metric("Avg Coverage", metrics.get("avg_daily_coverage", "-"))

    artifacts = load_detail_artifacts(selected)
    c1, c2, c3 = st.columns(3)
    rolling_df = build_rolling_ic_chart_df(artifacts.get("rolling_ic"))
    quantile_df = build_quantile_returns_chart_df(artifacts.get("daily_quantile_returns"))
    spread_df = build_spread_chart_df(artifacts.get("daily_spread"))
    if rolling_df.empty:
        c1.info("Rolling IC 暂无数据。")
    else:
        c1.line_chart(rolling_df.set_index("trade_date"))
    if quantile_df.empty:
        c2.info("Quantile Returns 暂无数据。")
    else:
        c2.line_chart(quantile_df.set_index("trade_date"))
    if spread_df.empty:
        c3.info("Spread 暂无数据。")
    else:
        c3.line_chart(spread_df.set_index("trade_date"))


def render_analysis_page(*, st_module: Any, index: dict[str, object], task_center: Any, artifacts_root: str, api: Any) -> None:
    del task_center, artifacts_root
    st = st_module
    render_analysis_page_shell(st_module=st)

    SORTABLE_METRICS = api.SORTABLE_METRICS
    _query_param_result_id = api._query_param_result_id
    _sync_overview_query_params = api._sync_overview_query_params
    build_comparison_summary = api.build_comparison_summary
    build_detail_context = api.build_detail_context
    build_metric_wide_dataframe = api.build_metric_wide_dataframe
    build_overview_dataframe = api.build_overview_dataframe
    build_quantile_returns_chart_df = api.build_quantile_returns_chart_df
    build_rolling_ic_chart_df = api.build_rolling_ic_chart_df
    build_spread_chart_df = api.build_spread_chart_df
    filter_and_sort_overview = api.filter_and_sort_overview
    format_dataframe_for_display = api.format_dataframe_for_display
    latest_factor_results = api.latest_factor_results
    load_detail_artifacts = api.load_detail_artifacts
    pd = api.pd
    read_overview_state_from_query = api.read_overview_state_from_query
    resolve_selected_result_id = api.resolve_selected_result_id

    latest_rows = [r for r in latest_factor_results(index) if isinstance(r, dict)]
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

    st.dataframe(format_dataframe_for_display(table_show_df), use_container_width=True, hide_index=True)

    op_rows = table_op_df.to_dict(orient="records")
    row_map = {str(r.get("result_id", "")): r for r in op_rows if str(r.get("result_id", ""))}
    latest_scope = [dict(r) for r in op_rows]
    selected_result_id, options = resolve_selected_result_id(
        query_result_id=_query_param_result_id(),
        latest_rows=latest_scope,
        all_rows=latest_scope,
    )
    if not selected_result_id and options:
        selected_result_id = str(options[0])
    detail_result_id = st.selectbox(
        "点击行进入详情（兼容模式）",
        options=options,
        index=options.index(selected_result_id) if selected_result_id in options else 0,
    )
    if str(st.query_params.get("result_id", "")) != str(detail_result_id):
        st.query_params["result_id"] = str(detail_result_id)

    compare_default = [detail_result_id] if detail_result_id else []
    selected_compare_ids = toolbar3.multiselect(
        "勾选对比结果（2-6）",
        options=options,
        default=[x for x in compare_default if x in options],
    )
    toolbar3.markdown(f"已选 {len(selected_compare_ids)} 个")
    if "analysis_compare_open" not in st.session_state:
        st.session_state["analysis_compare_open"] = False
    if toolbar3.button("打开对比 Drawer"):
        st.session_state["analysis_compare_open"] = True

    if st.session_state.get("analysis_compare_open", False):
        selected_records = [row_map[x] for x in selected_compare_ids if x in row_map]
        _render_compare_drawer(
            st=st,
            pd=pd,
            selected_records=selected_records,
            load_detail_artifacts=load_detail_artifacts,
            build_comparison_summary=build_comparison_summary,
            build_metric_wide_dataframe=build_metric_wide_dataframe,
            build_quantile_returns_chart_df=build_quantile_returns_chart_df,
            build_spread_chart_df=build_spread_chart_df,
        )
        if st.button("关闭对比 Drawer"):
            st.session_state["analysis_compare_open"] = False
        _render_lightweight_detail(
            st=st,
            selected=row_map.get(str(detail_result_id)),
            load_detail_artifacts=load_detail_artifacts,
            build_detail_context=build_detail_context,
            build_rolling_ic_chart_df=build_rolling_ic_chart_df,
            build_quantile_returns_chart_df=build_quantile_returns_chart_df,
            build_spread_chart_df=build_spread_chart_df,
        )
        return

    _render_lightweight_detail(
        st=st,
        selected=row_map.get(str(detail_result_id)),
        load_detail_artifacts=load_detail_artifacts,
        build_detail_context=build_detail_context,
        build_rolling_ic_chart_df=build_rolling_ic_chart_df,
        build_quantile_returns_chart_df=build_quantile_returns_chart_df,
        build_spread_chart_df=build_spread_chart_df,
    )
