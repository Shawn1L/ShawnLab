from __future__ import annotations

from typing import Any


def render_analysis_page_shell(*, st_module: Any) -> None:
    st_module.caption("当前为因子分析工作流，比较与高级分析已并入分析流程内。")


def render_analysis_page(*, st_module: Any, index: dict[str, object], task_center: Any, artifacts_root: str, api: Any) -> None:
    st = st_module
    render_analysis_page_shell(st_module=st)

    # Bind dependencies provided by entry script to keep this page module focused on orchestration.
    DEFAULT_FACTOR_SUMMARY_TOP_N = api.DEFAULT_FACTOR_SUMMARY_TOP_N
    FACTOR_COLOR_SELECTION_MAX = api.FACTOR_COLOR_SELECTION_MAX
    Path = api.Path
    SORTABLE_METRICS = api.SORTABLE_METRICS
    UTC = api.UTC
    _build_single_eval_task_plan = api._build_single_eval_task_plan
    _coerce_positive_int_like = api._coerce_positive_int_like
    _column_markdown_allow_html = api._column_markdown_allow_html
    _markdown_allow_html = api._markdown_allow_html
    _normalize_preprocessing_snapshot = api._normalize_preprocessing_snapshot
    _query_param_result_id = api._query_param_result_id
    _render_colored_factor_bar = api._render_colored_factor_bar
    _render_task_submit_preview = api._render_task_submit_preview
    _resolve_preprocessing_snapshot_for_submit = api._resolve_preprocessing_snapshot_for_submit
    _row_preprocessing_complete = api._row_preprocessing_complete
    _submit_batch_eval_task = api._submit_batch_eval_task
    _submit_coverage_task = api._submit_coverage_task
    _submit_single_eval_task_and_notify = api._submit_single_eval_task_and_notify
    _submit_topk_backtest_task = api._submit_topk_backtest_task
    _sync_overview_query_params = api._sync_overview_query_params
    attach_params_snapshot_to_session = api.attach_params_snapshot_to_session
    attach_result_to_session = api.attach_result_to_session
    attach_task_to_session = api.attach_task_to_session
    available_param_options = api.available_param_options
    build_backtest_option_label = api.build_backtest_option_label
    build_backtest_table = api.build_backtest_table
    build_coverage_timeline_df = api.build_coverage_timeline_df
    build_daily_ic_chart_df = api.build_daily_ic_chart_df
    build_detail_context = api.build_detail_context
    build_equity_compare_wide = api.build_equity_compare_wide
    build_factor_color_map = api.build_factor_color_map
    build_factor_distribution_hist_df = api.build_factor_distribution_hist_df
    build_ic_histogram_df = api.build_ic_histogram_df
    build_overview_chart_data = api.build_overview_chart_data
    build_overview_dataframe = api.build_overview_dataframe
    build_quantile_returns_chart_df = api.build_quantile_returns_chart_df
    build_rolling_ic_chart_df = api.build_rolling_ic_chart_df
    build_single_factor_export_bundle = api.build_single_factor_export_bundle
    build_spread_chart_df = api.build_spread_chart_df
    build_task_param_context = api.build_task_param_context
    create_research_session = api.create_research_session
    datetime = api.datetime
    filter_and_sort_overview = api.filter_and_sort_overview
    filter_rows_by_tags = api.filter_rows_by_tags
    find_matching_results = api.find_matching_results
    format_dataframe_for_display = api.format_dataframe_for_display
    format_metric_value = api.format_metric_value
    latest_factor_results = api.latest_factor_results
    load_detail_artifacts = api.load_detail_artifacts
    load_factor_tags = api.load_factor_tags
    load_research_sessions = api.load_research_sessions
    missing_artifact_message = api.missing_artifact_message
    pd = api.pd
    read_overview_state_from_query = api.read_overview_state_from_query
    resolve_color_scope = api.resolve_color_scope
    resolve_selected_result_id = api.resolve_selected_result_id
    sort_by_display_name = api.sort_by_display_name
    term_with_help = api.term_with_help
    upsert_factor_tags = api.upsert_factor_tags
    validate_task_params = api.validate_task_params
    versions_for_group = api.versions_for_group

    latest = latest_factor_results(index)
    all_rows = index.get("factor_results", [])
    if not isinstance(all_rows, list):
        all_rows = []
    base_df = build_overview_dataframe(latest)

    st.subheader("总览")
    _markdown_allow_html(
        f"{term_with_help('因子', '因子')} / {term_with_help('标签', '标签')} / "
        f"{term_with_help('分组数', '分组数')} / {term_with_help('Coverage', 'Coverage')}"
    )
    if base_df.empty:
        st.info("未发现可用 factor_result。")
        return

    query_state = read_overview_state_from_query(st.query_params)
    sort_by_default = query_state["sort_by"] if query_state["sort_by"] in SORTABLE_METRICS else "ic_ir"
    mode_options = ["gray", "hide", "only_low"]
    mode_default = query_state["low_coverage_mode"] if query_state["low_coverage_mode"] in mode_options else "gray"

    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)
    sort_by = filter_col1.selectbox("排序指标", options=SORTABLE_METRICS, index=SORTABLE_METRICS.index(sort_by_default))
    low_coverage_mode = filter_col2.selectbox(
        "低覆盖率处理",
        options=mode_options,
        format_func=lambda x: {"gray": "灰显", "hide": "过滤掉", "only_low": "仅低覆盖"}[x],
        index=mode_options.index(mode_default),
    )
    min_coverage = filter_col3.number_input(
        "Coverage阈值",
        min_value=0.0,
        max_value=1.0,
        value=float(query_state["min_coverage"]),
        step=0.05,
    )
    min_valid_days = int(
        filter_col4.number_input("最小有效天数", min_value=0, value=int(query_state["min_valid_days"]), step=1)
    )

    factor_options = sorted({str(x) for x in base_df["factor_name"].dropna().astype(str).tolist()})
    label_options = sorted({str(x) for x in base_df["label_name"].dropna().astype(str).tolist()})
    quantile_options = sorted({int(x) for x in pd.to_numeric(base_df["n_quantiles"], errors="coerce").dropna().astype(int).tolist()})
    min_start = pd.to_datetime(base_df["start_date"], errors="coerce").min()
    max_end = pd.to_datetime(base_df["end_date"], errors="coerce").max()

    filter_col5, filter_col6, filter_col7, filter_col8 = st.columns(4)
    factor_default = [x for x in query_state["factors"] if x in factor_options]
    label_default = [x for x in query_state["labels"] if x in label_options]
    quant_default = [x for x in query_state["quantiles"] if x in quantile_options]
    selected_factors = filter_col5.multiselect("因子", options=factor_options, default=factor_default)
    selected_labels = filter_col6.multiselect("标签", options=label_options, default=label_default)
    selected_quantiles = filter_col7.multiselect("分组数", options=quantile_options, default=quant_default)
    default_start = query_state.get("date_start")
    default_end = query_state.get("date_end")
    if default_start and default_end:
        start_ts = pd.to_datetime(default_start, errors="coerce")
        end_ts = pd.to_datetime(default_end, errors="coerce")
        if pd.notna(start_ts) and pd.notna(end_ts):
            date_default = (start_ts.date(), end_ts.date())
        else:
            date_default = (min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ()
    else:
        date_default = (min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ()
    date_range = filter_col8.date_input(
        "时间区间",
        value=date_default,
    )
    date_start = None
    date_end = None
    if isinstance(date_range, tuple) and len(date_range) == 2:
        date_start = str(date_range[0])
        date_end = str(date_range[1])

    _sync_overview_query_params(
        {
            "sort_by": sort_by,
            "low_coverage_mode": low_coverage_mode,
            "min_coverage": float(min_coverage),
            "min_valid_days": int(min_valid_days),
            "factors": selected_factors,
            "labels": selected_labels,
            "quantiles": selected_quantiles,
            "date_start": date_start,
            "date_end": date_end,
        }
    )

    tag_store_dir = Path(str(artifacts_root)) / "panel"
    factor_tags_map = load_factor_tags(store_dir=tag_store_dir)
    all_known_tags = sorted({t for tags in factor_tags_map.values() for t in tags})
    tag_col = st.columns(1)[0]
    selected_required_tags = tag_col.multiselect("因子标签筛选", options=all_known_tags, default=[])

    table = filter_and_sort_overview(
        base_df,
        sort_by=sort_by,
        factor_names=selected_factors,
        label_names=selected_labels,
        quantiles=selected_quantiles,
        date_start=date_start,
        date_end=date_end,
        min_coverage=float(min_coverage),
        min_valid_days=min_valid_days,
        low_coverage_mode=low_coverage_mode,
    )
    if selected_required_tags:
        filtered_rows = filter_rows_by_tags(
            [r for r in latest if isinstance(r, dict)],
            required_tags=[str(x) for x in selected_required_tags],
            tags_map=factor_tags_map,
        )
        filtered_ids = {str(r.get("result_id", "")) for r in filtered_rows}
        table = table[table["result_id"].astype(str).isin(filtered_ids)].reset_index(drop=True)
    displayed_factors = sorted({str(x) for x in table["factor_name"].dropna().astype(str).tolist()}) if not table.empty else []
    _color_scope, color_warn = resolve_color_scope(
        selected_factors=[str(x) for x in selected_factors],
        displayed_factors=displayed_factors,
        max_size=int(FACTOR_COLOR_SELECTION_MAX),
    )
    if color_warn:
        st.warning(color_warn)
    st.markdown("**任务快捷入口**")
    quick_col1, quick_col2 = st.columns(2)
    batch_start = date_start or str(base_df["start_date"].dropna().astype(str).min())
    batch_end = date_end or str(base_df["end_date"].dropna().astype(str).max())
    batch_factors = sorted({str(x) for x in table["factor_name"].dropna().astype(str).tolist()}) if not table.empty else []
    batch_labels = sorted({str(x) for x in table["label_name"].dropna().astype(str).tolist()}) if not table.empty else []
    batch_quantiles = (
        sorted({int(x) for x in pd.to_numeric(table["n_quantiles"], errors="coerce").dropna().astype(int).tolist()})
        if not table.empty
        else []
    )
    if quick_col1.button("发起批量评估任务（当前筛选）"):
        if table.empty or not batch_factors:
            st.warning("当前筛选下无可用因子，无法创建批量评估任务。")
        elif len(batch_labels) != 1:
            st.warning(f"当前筛选包含 {len(batch_labels)} 个标签，请先筛选到单一标签后再发起批量任务。")
        elif len(batch_quantiles) != 1:
            st.warning(f"当前筛选包含 {len(batch_quantiles)} 个分组数，请先筛选到单一分组数后再发起批量任务。")
        else:
            task, reused = _submit_batch_eval_task(
                task_center,
                factor_names=batch_factors,
                label_name=batch_labels[0],
                start_date=str(batch_start),
                end_date=str(batch_end),
                n_quantiles=int(batch_quantiles[0]),
                artifacts_root=artifacts_root,
            )
            if reused == "running":
                st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
            elif reused == "success":
                st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
            else:
                st.info(f"已创建批量评估任务: {task.get('task_id')}")
            task_center.tick()
    if quick_col2.button("发起 Coverage 任务（当前区间）"):
        if not batch_start or not batch_end:
            st.warning("当前区间无效，无法创建 coverage 任务。")
        else:
            task, reused = _submit_coverage_task(
                task_center,
                start_date=str(batch_start),
                end_date=str(batch_end),
                artifacts_root=artifacts_root,
            )
            if reused == "running":
                st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
            elif reused == "success":
                st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
            else:
                st.info(f"已创建 coverage 任务: {task.get('task_id')}")
            task_center.tick()

    st.markdown("**新建单因子评估任务**")
    new_task_context = build_task_param_context(
        preferred_start_date=str(batch_start or ""),
        preferred_end_date=str(batch_end or ""),
    )
    new_task_factors = [str(x) for x in new_task_context.get("available_factors", []) if str(x)]
    new_task_labels = [str(x) for x in new_task_context.get("available_labels", []) if str(x)]
    if not new_task_factors:
        new_task_factors = ["<资源不可用>"]
    if not new_task_labels:
        new_task_labels = ["<资源不可用>"]
    new_default_nq = int(new_task_context.get("default_n_quantiles", 10) or 10)
    new_default_start = pd.to_datetime(str(new_task_context.get("default_start_date", "")), errors="coerce")
    new_default_end = pd.to_datetime(str(new_task_context.get("default_end_date", "")), errors="coerce")
    create_pre_hash_options = sorted(
        {
            str(r.get("preprocessing_hash", ""))
            for r in all_rows
            if isinstance(r, dict) and str(r.get("preprocessing_hash", ""))
        }
    )
    if create_pre_hash_options:
        create_pre_hash_options = ["any"] + create_pre_hash_options
    else:
        create_pre_hash_options = ["any"]
    create_cols = st.columns(5)
    create_factor = create_cols[0].selectbox("新建任务: 因子", options=new_task_factors, index=0)
    create_label = create_cols[1].selectbox("新建任务: 标签", options=new_task_labels, index=0)
    create_nq = int(create_cols[2].number_input("新建任务: 分组数", min_value=2, value=max(2, new_default_nq), step=1))
    create_pre_hash = create_cols[3].selectbox("新建任务: 预处理Hash", options=create_pre_hash_options, index=0)
    create_date_range = create_cols[4].date_input(
        "新建任务: 时间区间",
        value=(
            new_default_start.date() if pd.notna(new_default_start) else pd.Timestamp("2025-01-01").date(),
            new_default_end.date() if pd.notna(new_default_end) else pd.Timestamp("2025-12-31").date(),
        ),
    )
    create_start = (
        str(create_date_range[0]) if isinstance(create_date_range, tuple) and len(create_date_range) == 2 else str(batch_start or "")
    )
    create_end = (
        str(create_date_range[1]) if isinstance(create_date_range, tuple) and len(create_date_range) == 2 else str(batch_end or "")
    )
    base_rows = [r for r in all_rows if isinstance(r, dict)]
    create_pre_snapshot, create_pre_error = _resolve_preprocessing_snapshot_for_submit(
        base_rows,
        preprocessing_hash=str(create_pre_hash),
    )
    if not isinstance(create_pre_snapshot, dict):
        create_pre_snapshot = _normalize_preprocessing_snapshot({})
    create_errors = validate_task_params(
        new_task_context,
        factor_name=str(create_factor),
        label_name=str(create_label),
        start_date=str(create_start),
        end_date=str(create_end),
        n_quantiles=int(create_nq),
    )
    if create_pre_error:
        create_errors = list(create_errors) + [str(create_pre_error)]
    create_plan = _build_single_eval_task_plan(
        factor_name=str(create_factor),
        label_name=str(create_label),
        start_date=str(create_start),
        end_date=str(create_end),
        n_quantiles=int(create_nq),
        artifacts_root=artifacts_root,
        factor_nan_policy=str(create_pre_snapshot["factor_nan_policy"]),
        label_nan_policy=str(create_pre_snapshot["label_nan_policy"]),
        winsorize_method=str(create_pre_snapshot["winsorize_method"]),
        standardize=bool(create_pre_snapshot["standardize"]),
        min_samples_per_day=int(create_pre_snapshot["min_samples_per_day"]),
    )
    _render_task_submit_preview(
        title="提交前确认（新建单因子任务）",
        task_type=str(create_plan["task_type"]),
        params=dict(create_plan["params"]) if isinstance(create_plan["params"], dict) else {},
        script_path=str(create_plan["script_path"]),
        out_dir=str(create_plan["out_dir"]),
    )
    if create_errors:
        st.warning("新建任务参数校验失败。")
        st.code("\n".join([f"- {x}" for x in create_errors]))
    matched_create: list[dict[str, object]] = []
    if str(create_pre_hash) != "any":
        matched_create = find_matching_results(
            base_rows,
            factor_name=str(create_factor),
            label_name=str(create_label),
            n_quantiles=int(create_nq),
            start_date=str(create_start),
            end_date=str(create_end),
            preprocessing_hash=str(create_pre_hash),
        )
    if matched_create:
        latest_match = matched_create[0]
        st.info(f"命中已有成功结果: {latest_match.get('result_id')}")
        if st.button("查看命中结果（新建入口）"):
            st.query_params["result_id"] = str(latest_match.get("result_id", ""))
        if st.button("重新运行该参数（新建入口）"):
            if not _row_preprocessing_complete(latest_match):
                st.warning("命中结果为 legacy 预处理上下文，无法无损复跑。请先选择非 legacy 结果。")
            else:
                latest_snapshot_raw = latest_match.get("preprocessing_snapshot")
                latest_snapshot = _normalize_preprocessing_snapshot(
                    dict(latest_snapshot_raw) if isinstance(latest_snapshot_raw, dict) and latest_snapshot_raw else create_pre_snapshot
                )
                _submit_single_eval_task_and_notify(
                    task_center,
                    factor_name=str(create_factor),
                    label_name=str(create_label),
                    start_date=str(create_start),
                    end_date=str(create_end),
                    n_quantiles=int(create_nq),
                    artifacts_root=artifacts_root,
                    factor_nan_policy=str(latest_snapshot["factor_nan_policy"]),
                    label_nan_policy=str(latest_snapshot["label_nan_policy"]),
                    winsorize_method=str(latest_snapshot["winsorize_method"]),
                    standardize=bool(latest_snapshot["standardize"]),
                    min_samples_per_day=int(latest_snapshot["min_samples_per_day"]),
                    allow_reuse=False,
                    created_message="已创建重新运行任务",
                )
    else:
        if st.button("提交新建单因子任务"):
            if create_errors:
                st.warning("新建任务参数校验失败。")
            else:
                _submit_single_eval_task_and_notify(
                    task_center,
                    factor_name=str(create_factor),
                    label_name=str(create_label),
                    start_date=str(create_start),
                    end_date=str(create_end),
                    n_quantiles=int(create_nq),
                    artifacts_root=artifacts_root,
                    factor_nan_policy=str(create_pre_snapshot["factor_nan_policy"]),
                    label_nan_policy=str(create_pre_snapshot["label_nan_policy"]),
                    winsorize_method=str(create_pre_snapshot["winsorize_method"]),
                    standardize=bool(create_pre_snapshot["standardize"]),
                    min_samples_per_day=int(create_pre_snapshot["min_samples_per_day"]),
                )

    def _gray_low_coverage(row: pd.Series) -> list[str]:
        if bool(row.get("low_coverage", False)) and low_coverage_mode == "gray":
            return ["background-color: #f2f2f2; color: #666666"] * len(row)
        return [""] * len(row)

    export_df = table.drop(columns=["start_ts", "end_ts"], errors="ignore")
    csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "导出当前结果 CSV",
        data=csv_bytes,
        file_name="factor_overview_filtered.csv",
        mime="text/csv",
    )

    if table.empty:
        st.warning("当前筛选条件下无结果。")
        return

    y_title = sort_by_display_name(str(sort_by))
    _markdown_allow_html(
        f"**Top 因子摘要（Top {int(DEFAULT_FACTOR_SUMMARY_TOP_N)}）** "
        f"<span style='color:#666;'>Y轴: {y_title}</span>"
    )
    factor_bar = build_overview_chart_data(table, sort_by=sort_by, top_n=int(DEFAULT_FACTOR_SUMMARY_TOP_N))
    bar_factors = [str(x) for x in factor_bar.get("factor_name", pd.Series(dtype=str)).astype(str).tolist()]
    factor_color_map = build_factor_color_map(bar_factors)
    if factor_color_map:
        legend_items = "".join(
            [
                f"<span style='display:inline-block;margin-right:12px;'>"
                f"<span style='display:inline-block;width:10px;height:10px;background:{c};border-radius:50%;margin-right:4px;'></span>{f}"
                f"</span>"
                for f, c in sorted(factor_color_map.items())
            ]
        )
        _markdown_allow_html(f"**因子颜色映射**: {legend_items}")
    _render_colored_factor_bar(factor_bar, y_title=y_title)

    display_df = format_dataframe_for_display(export_df.copy())
    st.dataframe(display_df.style.apply(_gray_low_coverage, axis=1), use_container_width=True, hide_index=True)
    st.subheader("详情入口")

    visible_ids = display_df["result_id"].astype(str).tolist()
    all_rows_dict = {
        str(r.get("result_id", "")): r
        for r in all_rows
        if isinstance(r, dict) and str(r.get("result_id", ""))
    }
    visible_rows_ordered = [all_rows_dict[rid] for rid in visible_ids if rid in all_rows_dict]
    visible_group_keys = {str(r.get("group_key", "")) for r in visible_rows_ordered}
    allowed_rows_ordered = list(visible_rows_ordered)
    allowed_ids = {str(r.get("result_id", "")) for r in allowed_rows_ordered}
    for r in all_rows:
        if not isinstance(r, dict):
            continue
        if str(r.get("group_key", "")) not in visible_group_keys:
            continue
        rid = str(r.get("result_id", ""))
        if not rid or rid in allowed_ids:
            continue
        allowed_rows_ordered.append(r)
        allowed_ids.add(rid)
    allowed_rows_dict = {
        str(r.get("result_id", "")): r
        for r in allowed_rows_ordered
        if str(r.get("result_id", ""))
    }

    query_result_id = _query_param_result_id()
    selected_seed, options = resolve_selected_result_id(
        query_result_id=query_result_id,
        latest_rows=visible_rows_ordered,
        all_rows=allowed_rows_ordered,
    )
    if not options:
        st.info("未发现可选结果。")
        return
    selected_index = options.index(selected_seed) if (selected_seed in options) else 0
    selected_result_id = st.selectbox("选择结果进入详情", options=options, index=selected_index)
    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
        st.query_params["result_id"] = str(selected_result_id)

    selected = allowed_rows_dict.get(str(selected_result_id))
    if not isinstance(selected, dict):
        st.warning("未找到选中的结果。")
        return

    st.subheader("单结果详情")
    st.markdown("**参数切换（优先读取已有结果）**")
    param_scope_rows = [r for r in allowed_rows_ordered if isinstance(r, dict)]
    param_options = available_param_options(param_scope_rows)
    task_param_context = build_task_param_context(
        preferred_start_date=str(selected.get("start_date", "")),
        preferred_end_date=str(selected.get("end_date", "")),
    )
    default_factor = str(selected.get("factor_name", ""))
    default_label = str(selected.get("label_name", ""))
    default_nq = int(selected.get("n_quantiles", 0) or 0)
    default_pre_hash = str(selected.get("preprocessing_hash", ""))
    selected_min_samples_per_day = (
        _coerce_positive_int_like(
            selected.get("summary_metrics", {}).get("min_samples_per_day", 30),
            default=30,
            min_value=1,
        )
        if isinstance(selected.get("summary_metrics", {}), dict)
        else 30
    )
    selected_pre_snapshot = _normalize_preprocessing_snapshot(
        dict(selected.get("preprocessing_snapshot", {})) if isinstance(selected.get("preprocessing_snapshot", {}), dict) else {}
    )
    selected_pre_snapshot["min_samples_per_day"] = int(selected_min_samples_per_day)
    task_factor_options = [str(x) for x in task_param_context.get("available_factors", []) if str(x)]
    task_label_options = [str(x) for x in task_param_context.get("available_labels", []) if str(x)]
    task_context_reasons = [str(x) for x in task_param_context.get("empty_reasons", []) if str(x)]
    if task_context_reasons:
        st.info("任务参数资源诊断:\n" + "\n".join([f"- {x}" for x in task_context_reasons[:4]]))
    if not task_factor_options:
        task_factor_options = ["<资源不可用>"]
    if not task_label_options:
        task_label_options = ["<资源不可用>"]
    quantile_options = sorted(
        {
            int(x)
            for x in [task_param_context.get("default_n_quantiles", 10), default_nq]
            + [int(v) for v in param_options.get("n_quantiles", [])]
            if int(x or 0) >= 2
        }
    )
    if not quantile_options:
        quantile_options = [10]
    param_cols = st.columns(5)
    chosen_factor = param_cols[0].selectbox(
        "参数: 因子",
        options=task_factor_options,
        index=(task_factor_options.index(default_factor) if default_factor in task_factor_options else 0),
    )
    chosen_label = param_cols[1].selectbox(
        "参数: 标签",
        options=task_label_options,
        index=(task_label_options.index(default_label) if default_label in task_label_options else 0),
    )
    chosen_nq = int(param_cols[2].number_input("参数: 分组数", min_value=2, value=int(default_nq or quantile_options[0]), step=1))
    pre_hash_options = ["any"] + [h for h in param_options["preprocessing_hash"] if h]
    chosen_pre_hash = param_cols[3].selectbox(
        "参数: 预处理Hash",
        options=pre_hash_options,
        index=(pre_hash_options.index(default_pre_hash) if default_pre_hash in pre_hash_options else 0),
    )
    context_start = pd.to_datetime(str(task_param_context.get("default_start_date", "")), errors="coerce")
    context_end = pd.to_datetime(str(task_param_context.get("default_end_date", "")), errors="coerce")
    current_start = pd.to_datetime(str(selected.get("start_date", "")), errors="coerce")
    current_end = pd.to_datetime(str(selected.get("end_date", "")), errors="coerce")
    chosen_date_range = param_cols[4].date_input(
        "参数: 时间区间",
        value=(
            current_start.date()
            if pd.notna(current_start)
            else (context_start.date() if pd.notna(context_start) else pd.Timestamp("2025-01-01").date()),
            current_end.date()
            if pd.notna(current_end)
            else (context_end.date() if pd.notna(context_end) else pd.Timestamp("2025-12-31").date()),
        ),
    )
    chosen_start = str(chosen_date_range[0]) if isinstance(chosen_date_range, tuple) and len(chosen_date_range) == 2 else str(selected.get("start_date", ""))
    chosen_end = str(chosen_date_range[1]) if isinstance(chosen_date_range, tuple) and len(chosen_date_range) == 2 else str(selected.get("end_date", ""))
    default_pre_hash_choice = default_pre_hash if default_pre_hash else "any"
    params_changed = any(
        [
            str(chosen_factor) != str(default_factor),
            str(chosen_label) != str(default_label),
            int(chosen_nq) != int(default_nq),
            str(chosen_pre_hash) != str(default_pre_hash_choice),
            str(chosen_start) != str(selected.get("start_date", "")),
            str(chosen_end) != str(selected.get("end_date", "")),
        ]
    )
    chosen_pre_snapshot, chosen_pre_error = _resolve_preprocessing_snapshot_for_submit(
        param_scope_rows,
        preprocessing_hash=str(chosen_pre_hash),
        fallback_snapshot=selected_pre_snapshot,
    )
    if not isinstance(chosen_pre_snapshot, dict):
        chosen_pre_snapshot = _normalize_preprocessing_snapshot(selected_pre_snapshot)
    if params_changed:
        validate_errors = validate_task_params(
            task_param_context,
            factor_name=str(chosen_factor),
            label_name=str(chosen_label),
            start_date=str(chosen_start),
            end_date=str(chosen_end),
            n_quantiles=int(chosen_nq),
        )
        if chosen_pre_error:
            validate_errors = list(validate_errors) + [str(chosen_pre_error)]
        if validate_errors:
            st.warning("任务参数校验失败，无法提交。")
            st.code("\n".join([f"- {x}" for x in validate_errors]))
        else:
            changed_plan = _build_single_eval_task_plan(
                factor_name=str(chosen_factor),
                label_name=str(chosen_label),
                start_date=str(chosen_start),
                end_date=str(chosen_end),
                n_quantiles=int(chosen_nq),
                artifacts_root=artifacts_root,
                factor_nan_policy=str(chosen_pre_snapshot["factor_nan_policy"]),
                label_nan_policy=str(chosen_pre_snapshot["label_nan_policy"]),
                winsorize_method=str(chosen_pre_snapshot["winsorize_method"]),
                standardize=bool(chosen_pre_snapshot["standardize"]),
                min_samples_per_day=int(chosen_pre_snapshot["min_samples_per_day"]),
            )
            _render_task_submit_preview(
                title="提交前确认（详情参数）",
                task_type=str(changed_plan["task_type"]),
                params=dict(changed_plan["params"]) if isinstance(changed_plan["params"], dict) else {},
                script_path=str(changed_plan["script_path"]),
                out_dir=str(changed_plan["out_dir"]),
            )
            matched = find_matching_results(
                param_scope_rows,
                factor_name=chosen_factor,
                label_name=chosen_label,
                n_quantiles=chosen_nq,
                start_date=chosen_start,
                end_date=chosen_end,
                preprocessing_hash=chosen_pre_hash,
            ) if str(chosen_pre_hash) != "any" else []
            if not matched:
                st.warning("未找到匹配参数结果。")
                if st.button("创建评估任务（当前参数）"):
                    _submit_single_eval_task_and_notify(
                        task_center,
                        factor_name=chosen_factor,
                        label_name=chosen_label,
                        start_date=chosen_start,
                        end_date=chosen_end,
                        n_quantiles=int(chosen_nq),
                        artifacts_root=artifacts_root,
                        factor_nan_policy=str(chosen_pre_snapshot["factor_nan_policy"]),
                        label_nan_policy=str(chosen_pre_snapshot["label_nan_policy"]),
                        winsorize_method=str(chosen_pre_snapshot["winsorize_method"]),
                        standardize=bool(chosen_pre_snapshot["standardize"]),
                        min_samples_per_day=int(chosen_pre_snapshot["min_samples_per_day"]),
                    )
            else:
                matched_latest = matched[0]
                st.info(f"命中已有结果: {matched_latest.get('result_id')}")
                if st.button("查看已有结果（当前参数）"):
                    selected_result_id = str(matched_latest.get("result_id", selected_result_id))
                    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
                        st.query_params["result_id"] = str(selected_result_id)
                if st.button("重新运行（当前参数）"):
                    rerun_snapshot_raw = matched_latest.get("preprocessing_snapshot")
                    if not _row_preprocessing_complete(matched_latest):
                        st.warning("命中结果为 legacy 预处理上下文，无法无损复跑。请先选择非 legacy 结果。")
                        rerun_snapshot = None
                    else:
                        rerun_snapshot = _normalize_preprocessing_snapshot(
                            dict(rerun_snapshot_raw) if isinstance(rerun_snapshot_raw, dict) and rerun_snapshot_raw else chosen_pre_snapshot
                        )
                    if rerun_snapshot is not None:
                        _submit_single_eval_task_and_notify(
                            task_center,
                            factor_name=str(chosen_factor),
                            label_name=str(chosen_label),
                            start_date=str(chosen_start),
                            end_date=str(chosen_end),
                            n_quantiles=int(chosen_nq),
                            artifacts_root=artifacts_root,
                            factor_nan_policy=str(rerun_snapshot["factor_nan_policy"]),
                            label_nan_policy=str(rerun_snapshot["label_nan_policy"]),
                            winsorize_method=str(rerun_snapshot["winsorize_method"]),
                            standardize=bool(rerun_snapshot["standardize"]),
                            min_samples_per_day=int(rerun_snapshot["min_samples_per_day"]),
                            allow_reuse=False,
                            created_message="已创建重新运行任务",
                        )

    if st.button("发起单因子评估（当前详情参数）"):
        if not _row_preprocessing_complete(selected):
            st.warning("当前结果为 legacy 预处理上下文，缺少完整快照，无法无损复跑。")
            return
        selected_validate_errors = validate_task_params(
            task_param_context,
            factor_name=str(selected.get("factor_name", "")),
            label_name=str(selected.get("label_name", "")),
            start_date=str(selected.get("start_date", "")),
            end_date=str(selected.get("end_date", "")),
            n_quantiles=int(selected.get("n_quantiles", 0) or 10),
        )
        if selected_validate_errors:
            st.warning("任务参数校验失败，无法提交。")
            st.code("\n".join([f"- {x}" for x in selected_validate_errors]))
        else:
            _submit_single_eval_task_and_notify(
                task_center,
                factor_name=str(selected.get("factor_name", "")),
                label_name=str(selected.get("label_name", "")),
                start_date=str(selected.get("start_date", "")),
                end_date=str(selected.get("end_date", "")),
                n_quantiles=int(selected.get("n_quantiles", 0) or 10),
                artifacts_root=artifacts_root,
                factor_nan_policy=str(selected_pre_snapshot["factor_nan_policy"]),
                label_nan_policy=str(selected_pre_snapshot["label_nan_policy"]),
                winsorize_method=str(selected_pre_snapshot["winsorize_method"]),
                standardize=bool(selected_pre_snapshot["standardize"]),
                min_samples_per_day=int(selected_pre_snapshot["min_samples_per_day"]),
            )

    cols = st.columns(4)
    cols[0].metric("Factor", str(selected.get("factor_name", "")))
    cols[1].metric("Label", str(selected.get("label_name", "")))
    cols[2].metric("Date Range", f"{selected.get('start_date', '')} ~ {selected.get('end_date', '')}")
    cols[3].metric("Generated At", str(selected.get("generated_at", "")))

    versions = versions_for_group(index, str(selected.get("group_key", "")))
    version_label_to_id: dict[str, str] = {}
    for v in versions:
        rid = str(v.get("result_id", ""))
        generated_at = str(v.get("generated_at", ""))
        is_latest = bool(v.get("is_latest", False))
        label = f"{generated_at} | {rid}" + (" | latest" if is_latest else "")
        version_label_to_id[label] = rid
    version_labels = list(version_label_to_id.keys())
    default_version_label = next((k for k, rid in version_label_to_id.items() if rid == str(selected_result_id)), None)
    if default_version_label is None and version_labels:
        default_version_label = version_labels[0]

    st.markdown("**版本切换**")
    chosen_version_label = st.selectbox(
        "同参数组合历史版本",
        options=version_labels,
        index=(version_labels.index(default_version_label) if (default_version_label in version_labels) else 0),
    )
    chosen_version_id = version_label_to_id.get(chosen_version_label, str(selected_result_id))
    if chosen_version_id != str(selected_result_id):
        selected = allowed_rows_dict.get(chosen_version_id) or all_rows_dict.get(chosen_version_id) or next(
            (v for v in versions if str(v.get("result_id", "")) == chosen_version_id),
            selected,
        )
        selected_result_id = chosen_version_id
    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
        st.query_params["result_id"] = str(selected_result_id)
    context = build_detail_context(selected)
    st.markdown(
        f"**当前版本**: `{context['result_id']}`  \n"
        f"**研究上下文**: `{context['factor_name']} | {context['label_name']} | {context['start_date']}~{context['end_date']}`  \n"
        f"**生成时间**: `{context['generated_at']}`"
    )
    with st.expander("版本上下文（调试/核对）", expanded=False):
        st.code(context["group_key"] or "(empty)")

    m = selected.get("summary_metrics", {})

    _markdown_allow_html(f"**{term_with_help('核心摘要卡片', 'IC IR')}**")
    cols2 = st.columns(6)
    cols2[0].metric("IC IR", format_metric_value("ic_ir", m.get("ic_ir")))
    cols2[1].metric("Mean IC", format_metric_value("mean_ic", m.get("mean_ic")))
    cols2[2].metric("Spread IR", format_metric_value("spread_ir", m.get("spread_ir")))
    cols2[3].metric("Avg Coverage", format_metric_value("avg_daily_coverage", m.get("avg_daily_coverage")))
    cols2[4].metric("Coverage Days", format_metric_value("coverage_days", m.get("coverage_days")))
    cols2[5].metric("Valid Days", format_metric_value("valid_days", m.get("valid_days")))

    st.markdown("**详情导出（PNG/PDF/Markdown）**")
    export_bundle = build_single_factor_export_bundle(selected)
    export_cols = st.columns(3)
    factor_label = str(selected.get("factor_name", "factor"))
    rid_label = str(selected.get("result_id", "result"))
    safe_name = f"{factor_label}_{rid_label}"
    export_cols[0].download_button(
        "导出详情 PNG",
        data=export_bundle["png"],
        file_name=f"{safe_name}.png",
        mime="image/png",
    )
    export_cols[1].download_button(
        "导出详情 PDF",
        data=export_bundle["pdf"],
        file_name=f"{safe_name}.pdf",
        mime="application/pdf",
    )
    export_cols[2].download_button(
        "导出详情 Markdown",
        data=export_bundle["markdown"],
        file_name=f"{safe_name}.md",
        mime="text/markdown",
    )

    st.markdown("**Research Session**")
    session_store_dir = Path(str(artifacts_root)) / "panel"
    sessions = load_research_sessions(store_dir=session_store_dir)
    detail_params_snapshot = {
        "factor_name": str(selected.get("factor_name", "")),
        "label_name": str(selected.get("label_name", "")),
        "start_date": str(selected.get("start_date", "")),
        "end_date": str(selected.get("end_date", "")),
        "n_quantiles": int(selected.get("n_quantiles", 0) or 0),
        "preprocessing_hash": str(selected.get("preprocessing_hash", "")),
    }
    if st.button("创建 Session 并加入当前结果"):
        created = create_research_session(
            store_dir=session_store_dir,
            name=f"{selected.get('factor_name', 'factor')}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}",
            description="created_from_detail",
        )
        created_id = str(created.get("session_id", ""))
        sessions = attach_result_to_session(store_dir=session_store_dir, session_id=created_id, result=selected)
        sessions = attach_params_snapshot_to_session(
            store_dir=session_store_dir,
            session_id=created_id,
            params=detail_params_snapshot,
            source="detail_page",
            linked_result_id=str(selected.get("result_id", "")),
        )
        st.info(f"已创建 session: {created.get('name')} ({created.get('session_id')})")
    if sessions:
        session_options = [f"{s.get('name','')} | {s.get('session_id','')}" for s in sessions]
        chosen_session_label = st.selectbox("选择已有 Session", options=session_options, index=0)
        chosen_session_id = chosen_session_label.split("|")[-1].strip()
        if st.button("加入选中 Session"):
            sessions = attach_result_to_session(store_dir=session_store_dir, session_id=chosen_session_id, result=selected)
            st.info(f"已加入 session: {chosen_session_id}")
        if st.button("将当前参数快照加入 Session"):
            sessions = attach_params_snapshot_to_session(
                store_dir=session_store_dir,
                session_id=chosen_session_id,
                params=detail_params_snapshot,
                source="detail_page",
                linked_result_id=str(selected.get("result_id", "")),
            )
            st.info(f"已写入参数快照: {chosen_session_id}")

        task_rows = task_center.list_tasks()
        task_labels = [
            f"{str(t.get('created_at',''))} | {str(t.get('task_type',''))} | {str(t.get('status',''))} | {str(t.get('task_id',''))}"
            for t in task_rows
            if str(t.get("task_id", ""))
        ]
        if task_labels:
            chosen_task_label = st.selectbox("选择任务加入 Session", options=task_labels, index=0)
            chosen_task_id = chosen_task_label.split("|")[-1].strip()
            selected_task = next((t for t in task_rows if str(t.get("task_id", "")) == chosen_task_id), None)
            if st.button("将选中任务加入 Session") and isinstance(selected_task, dict):
                sessions = attach_task_to_session(store_dir=session_store_dir, session_id=chosen_session_id, task=selected_task)
                st.info(f"已加入任务: {chosen_task_id}")
        session_df = pd.DataFrame(
            [
                {
                    "session_id": s.get("session_id"),
                    "name": s.get("name"),
                    "result_count": len(s.get("result_ids", [])),
                    "task_count": len(s.get("task_ids", [])),
                    "params_count": len(s.get("params_snapshots", [])),
                    "updated_at_utc": s.get("updated_at_utc"),
                }
                for s in sessions
            ]
        )
        st.dataframe(session_df, use_container_width=True, hide_index=True)
    else:
        st.info("暂无 session。")

    st.markdown("**因子标签体系（轻量）**")
    tag_presets = [
        "momentum",
        "reversal",
        "quality",
        "value",
        "volatility",
        "liquidity",
        "size",
        "growth",
    ]
    factor_name = str(selected.get("factor_name", ""))
    current_tags = factor_tags_map.get(factor_name, [])
    tag_options = sorted({str(x) for x in tag_presets + current_tags if str(x)})
    chosen_tags = st.multiselect("当前因子标签", options=tag_options, default=current_tags)
    if st.button("保存当前因子标签"):
        factor_tags_map = upsert_factor_tags(store_dir=tag_store_dir, factor_name=factor_name, tags=[str(x) for x in chosen_tags])
        st.info(f"已保存标签: {factor_name} -> {','.join(factor_tags_map.get(factor_name, []))}")

    _markdown_allow_html(f"**{term_with_help('TopK 回测联动（默认模板）', '回测联动')}**")
    bt_col1, bt_col2, bt_col3, bt_col4 = st.columns(4)
    bt_k = int(bt_col1.number_input("回测参数: TopK", min_value=1, value=20, step=1))
    bt_rebalance = bt_col2.selectbox("回测参数: 调仓频率", options=["weekly", "daily"], index=0)
    bt_max_weight = float(bt_col3.number_input("回测参数: 单仓上限", min_value=0.01, max_value=1.0, value=0.2, step=0.01))
    bt_mode = bt_col4.selectbox(
        "回测参数: 排序方向",
        options=["desc(高分优先)", "asc(低分优先)"],
        index=0,
    )
    bt_ascending = bt_mode.startswith("asc")
    if st.button("发起 TopK 回测（当前详情）"):
        task, reused = _submit_topk_backtest_task(
            task_center,
            factor_name=str(selected.get("factor_name", "")),
            label_name=str(selected.get("label_name", "")),
            start_date=str(selected.get("start_date", "")),
            end_date=str(selected.get("end_date", "")),
            n_quantiles=int(selected.get("n_quantiles", 0) or 0),
            preprocessing_hash=str(selected.get("preprocessing_hash", "")),
            artifacts_root=artifacts_root,
            k=int(bt_k),
            rebalance_freq=str(bt_rebalance),
            ascending=bool(bt_ascending),
            max_position_weight=float(bt_max_weight),
        )
        if reused == "running":
            st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
        elif reused == "success":
            st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
        else:
            st.info(f"已创建 TopK 回测任务: {task.get('task_id')}")
        task_center.tick()

    linked_backtests = selected.get("linked_backtests", [])
    if not isinstance(linked_backtests, list):
        linked_backtests = []
    st.markdown("**当前因子已关联回测**")
    linked_df = build_backtest_table([bt for bt in linked_backtests if isinstance(bt, dict)])
    if linked_df.empty:
        st.info("当前因子/区间暂无已关联回测。")
    else:
        st.dataframe(format_dataframe_for_display(linked_df), use_container_width=True, hide_index=True)

    st.markdown("**多回测比较（因子内/跨因子）**")
    all_backtests = index.get("backtests", [])
    if not isinstance(all_backtests, list):
        all_backtests = []
    factor_bt_options = sorted({str(bt.get("factor_name", "")) for bt in all_backtests if str(bt.get("factor_name", ""))})
    default_bt_factors = [str(selected.get("factor_name", ""))] if str(selected.get("factor_name", "")) in factor_bt_options else []
    cmp_col1, cmp_col2 = st.columns(2)
    cmp_factors = cmp_col1.multiselect("比较回测: 因子", options=factor_bt_options, default=default_bt_factors)
    cmp_scope = cmp_col2.selectbox("比较回测: 区间范围", options=["仅当前研究区间", "全部区间"], index=0)
    bt_candidates: list[dict[str, object]] = []
    for bt in all_backtests:
        if not isinstance(bt, dict):
            continue
        if cmp_factors and str(bt.get("factor_name", "")) not in set(str(x) for x in cmp_factors):
            continue
        if cmp_scope == "仅当前研究区间":
            if str(bt.get("start", "")) != str(selected.get("start_date", "")):
                continue
            if str(bt.get("end", "")) != str(selected.get("end_date", "")):
                continue
        bt_candidates.append(bt)
    bt_candidates.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    option_map = {build_backtest_option_label(bt): bt for bt in bt_candidates}
    option_labels = list(option_map.keys())
    default_bt_labels = option_labels[: min(3, len(option_labels))]
    selected_bt_labels = st.multiselect("选择回测结果用于比较", options=option_labels, default=default_bt_labels)
    chosen_backtests = [option_map[x] for x in selected_bt_labels if x in option_map]
    if len(chosen_backtests) < 2:
        st.info("请选择至少 2 条回测结果进行比较。")
    else:
        bt_compare_table = build_backtest_table(chosen_backtests)
        st.dataframe(format_dataframe_for_display(bt_compare_table), use_container_width=True, hide_index=True)
        bt_wide = build_equity_compare_wide(chosen_backtests, max_points=1200)
        if bt_wide.empty or len(bt_wide.columns) <= 1:
            st.info("所选回测缺少 equity_curve 数据。")
        else:
            st.line_chart(bt_wide.set_index("trade_date"))

    show_detail_artifacts = True
    toggle_fn = getattr(st, "toggle", None)
    if callable(toggle_fn):
        show_detail_artifacts = bool(toggle_fn("加载详情图表与明细产物", value=False))
    if not show_detail_artifacts:
        st.info("详情图表按需加载。开启“加载详情图表与明细产物”后再读取 parquet。")
        return

    artifacts = load_detail_artifacts(selected)
    daily_ic_df = build_daily_ic_chart_df(artifacts["daily_ic"])
    rolling_ic_df = build_rolling_ic_chart_df(artifacts["rolling_ic"])
    quantile_df = build_quantile_returns_chart_df(artifacts["daily_quantile_returns"])
    spread_df = build_spread_chart_df(artifacts["daily_spread"])
    coverage_df = build_coverage_timeline_df(artifacts["daily_load_stats"])
    factor_dist_hist = build_factor_distribution_hist_df(artifacts["factor_distribution"])
    ic_hist_df = build_ic_histogram_df(artifacts["daily_ic"])

    chart_col1, chart_col2 = st.columns(2)
    _column_markdown_allow_html(chart_col1, f"**{term_with_help('Daily IC / Rank IC', 'IC')}**")
    if daily_ic_df.empty:
        chart_col1.info(missing_artifact_message("daily_ic.parquet"))
    else:
        chart_col1.line_chart(daily_ic_df.set_index("trade_date"))
    _column_markdown_allow_html(chart_col2, f"**{term_with_help('Rolling IC', 'Rolling IC')}**")
    if rolling_ic_df.empty:
        chart_col2.info(missing_artifact_message("rolling_ic.parquet"))
    else:
        chart_col2.line_chart(rolling_ic_df.set_index("trade_date"))

    chart_col3, chart_col4 = st.columns(2)
    _column_markdown_allow_html(chart_col3, f"**{term_with_help('Quantile Returns', 'Quantile Returns')}**")
    if quantile_df.empty:
        chart_col3.info(missing_artifact_message("daily_quantile_returns.parquet"))
    else:
        chart_col3.line_chart(quantile_df.set_index("trade_date"))
    chart_col4.markdown("**Spread 曲线**")
    if spread_df.empty:
        chart_col4.info(missing_artifact_message("daily_spread.parquet"))
    else:
        chart_col4.line_chart(spread_df.set_index("trade_date"))

    chart_col5, chart_col6 = st.columns(2)
    _column_markdown_allow_html(chart_col5, f"**{term_with_help('Coverage Timeline', 'Coverage')}**")
    if coverage_df.empty:
        chart_col5.info(missing_artifact_message("daily_load_stats.parquet"))
    else:
        c = coverage_df[["trade_date", "coverage_ratio"]].copy()
        chart_col5.line_chart(c.set_index("trade_date"))
    chart_col6.markdown("**Factor Distribution (Quantile 平均样本数)**")
    if factor_dist_hist.empty:
        chart_col6.info(missing_artifact_message("factor_distribution.parquet"))
    else:
        chart_col6.bar_chart(factor_dist_hist.set_index("quantile")["n"])

    st.markdown("**IC Histogram**")
    if ic_hist_df.empty:
        st.info(missing_artifact_message("daily_ic.parquet"))
    else:
        st.bar_chart(ic_hist_df.set_index("bin")["count"])

    st.markdown("**历史版本列表**")
    version_df = pd.DataFrame(
        [
            {
                "result_id": v.get("result_id"),
                "generated_at": v.get("generated_at"),
                "is_latest": v.get("is_latest"),
                "artifact_root": v.get("artifact_root"),
            }
            for v in versions
        ]
    )
    st.dataframe(version_df, use_container_width=True, hide_index=True)

    st.markdown("**原始产物入口**")
    paths = selected.get("artifact_paths", {})
    path_df = pd.DataFrame([{"artifact": k, "path": v} for k, v in paths.items()])
    st.dataframe(path_df, use_container_width=True, hide_index=True)

