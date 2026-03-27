from __future__ import annotations

from typing import Any
from qfrf.panel.presentation import format_metric_value, render_html_markdown, term_with_help


def _is_legacy_row(row: dict[str, object]) -> bool:
    if "preprocessing_complete" in row:
        return not bool(row.get("preprocessing_complete"))
    return False


def _missing_status(
    *,
    all_rows: list[dict[str, object]],
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    preprocessing_hash: str,
    find_matching_results: Any,
    validate_task_params: Any,
    build_task_param_context: Any,
) -> tuple[str, str]:
    exact_any = find_matching_results(
        all_rows,
        factor_name=factor_name,
        label_name=label_name,
        n_quantiles=int(n_quantiles),
        start_date=start_date,
        end_date=end_date,
    )
    exact_with_pre = find_matching_results(
        all_rows,
        factor_name=factor_name,
        label_name=label_name,
        n_quantiles=int(n_quantiles),
        start_date=start_date,
        end_date=end_date,
        preprocessing_hash=preprocessing_hash,
    )
    if exact_with_pre:
        return "ok", ""
    if exact_any and str(preprocessing_hash or "").strip() not in {"", "any"}:
        return "无结果", "当前参数下存在结果，但不包含所选 preprocessing hash。"

    ctx = build_task_param_context(
        preferred_start_date=start_date,
        preferred_end_date=end_date,
    )
    errors = validate_task_params(
        ctx,
        factor_name=factor_name,
        label_name=label_name,
        start_date=start_date,
        end_date=end_date,
        n_quantiles=int(n_quantiles),
    )
    if errors:
        return "资源不存在", "；".join([str(x) for x in errors[:2]])
    return "尚未运行", "参数合法但未命中产物，可去任务中心创建。"


def render_detail_page(
    *,
    st_module: Any,
    state_module: Any | None = None,
    index: dict[str, object],
    selected_record: dict[str, object] | None,
    all_rows: list[dict[str, object]],
    api: Any,
) -> None:
    st = st_module
    state = state_module if state_module is not None else st_module
    if not isinstance(selected_record, dict):
        st.info("请先从结果表选择一个结果。")
        return

    build_detail_context = api.build_detail_context
    build_coverage_timeline_df = api.build_coverage_timeline_df
    build_quantile_returns_chart_df = api.build_quantile_returns_chart_df
    build_rolling_ic_chart_df = api.build_rolling_ic_chart_df
    build_spread_chart_df = api.build_spread_chart_df
    build_task_param_context = api.build_task_param_context
    find_matching_results = api.find_matching_results
    load_detail_artifacts = api.load_detail_artifacts
    missing_artifact_message = api.missing_artifact_message
    pd = api.pd
    validate_task_params = api.validate_task_params
    versions_for_group = api.versions_for_group

    context = build_detail_context(selected_record)
    render_html_markdown(st, '<div id="detail-analysis"></div>')
    st.markdown("### 详情分析")
    st.markdown(
        f"`{context.get('factor_name','')}` | "
        f"`{context.get('label_name','')}` | "
        f"`{context.get('start_date','')}~{context.get('end_date','')}` | "
        f"`q={selected_record.get('n_quantiles','')}`"
    )

    # Parameter toolbar (default visible fields only).
    p1, p2, p3, p4 = st.columns(4)
    factor_options = sorted({str(r.get("factor_name", "")) for r in all_rows if str(r.get("factor_name", ""))})
    label_options = sorted({str(r.get("label_name", "")) for r in all_rows if str(r.get("label_name", ""))})
    quantile_options = sorted({int(r.get("n_quantiles", 0) or 0) for r in all_rows if int(r.get("n_quantiles", 0) or 0) > 0})
    q_value = int(selected_record.get("n_quantiles", 0) or 10)
    factor_name = p1.selectbox(
        "参数: 因子",
        options=factor_options or [str(selected_record.get("factor_name", ""))],
        index=(factor_options.index(str(selected_record.get("factor_name", ""))) if str(selected_record.get("factor_name", "")) in factor_options else 0),
    )
    label_name = p2.selectbox(
        "参数: label",
        options=label_options or [str(selected_record.get("label_name", ""))],
        index=(label_options.index(str(selected_record.get("label_name", ""))) if str(selected_record.get("label_name", "")) in label_options else 0),
    )
    date_value = p3.date_input(
        "参数: 时间区间",
        value=(
            pd.to_datetime(str(selected_record.get("start_date", "")), errors="coerce").date(),
            pd.to_datetime(str(selected_record.get("end_date", "")), errors="coerce").date(),
        ),
    )
    n_quantiles = int(
        p4.selectbox(
            "参数: 分组数",
            options=(quantile_options or [q_value]),
            index=((quantile_options.index(q_value) if q_value in quantile_options else 0) if quantile_options else 0),
        )
    )
    start_date = str(date_value[0]) if isinstance(date_value, tuple) and len(date_value) == 2 else str(selected_record.get("start_date", ""))
    end_date = str(date_value[1]) if isinstance(date_value, tuple) and len(date_value) == 2 else str(selected_record.get("end_date", ""))

    # More params: version + preprocessing hash.
    pre_hash = str(selected_record.get("preprocessing_hash", "")).strip()
    chosen_version_id = str(selected_record.get("result_id", ""))
    with st.expander("更多参数", expanded=False):
        pre_options = sorted(
            {
                str(r.get("preprocessing_hash", ""))
                for r in all_rows
                if str(r.get("factor_name", "")) == str(factor_name)
                and str(r.get("label_name", "")) == str(label_name)
                and int(r.get("n_quantiles", 0) or 0) == int(n_quantiles)
                and str(r.get("start_date", "")) == str(start_date)
                and str(r.get("end_date", "")) == str(end_date)
                and str(r.get("preprocessing_hash", ""))
            }
        )
        if not pre_options:
            pre_options = [pre_hash] if pre_hash else ["any"]
        selected_pre_hash = st.selectbox(
            "参数: preprocessing hash",
            options=pre_options,
            index=(pre_options.index(pre_hash) if pre_hash in pre_options else 0),
        )
        matched = find_matching_results(
            all_rows,
            factor_name=str(factor_name),
            label_name=str(label_name),
            n_quantiles=int(n_quantiles),
            start_date=str(start_date),
            end_date=str(end_date),
            preprocessing_hash=str(selected_pre_hash),
        )
        version_options = [f"{str(r.get('generated_at',''))} | {str(r.get('result_id',''))}" for r in matched]
        if version_options:
            chosen_version_label = st.selectbox("参数: 版本", options=version_options, index=0)
            chosen_version_id = str(chosen_version_label.split("|")[-1]).strip()
        else:
            group_key = str(selected_record.get("group_key", ""))
            versions = versions_for_group(index, group_key) if group_key else []
            version_options = [f"{str(v.get('generated_at',''))} | {str(v.get('result_id',''))}" for v in versions]
            if version_options:
                chosen_version_label = st.selectbox("参数: 版本", options=version_options, index=0)
                chosen_version_id = str(chosen_version_label.split("|")[-1]).strip()
        pre_hash = str(selected_pre_hash)

    full_row_map = {str(r.get("result_id", "")): r for r in all_rows if str(r.get("result_id", ""))}
    active = full_row_map.get(chosen_version_id)
    if isinstance(active, dict):
        # Guard against stale version selection when toolbar params changed.
        if str(active.get("factor_name", "")) != str(factor_name):
            active = None
        elif str(active.get("label_name", "")) != str(label_name):
            active = None
        elif str(active.get("start_date", "")) != str(start_date):
            active = None
        elif str(active.get("end_date", "")) != str(end_date):
            active = None
        elif int(active.get("n_quantiles", 0) or 0) != int(n_quantiles):
            active = None
        elif str(pre_hash or "").strip() not in {"", "any"} and str(active.get("preprocessing_hash", "")) != str(pre_hash):
            active = None
    if not isinstance(active, dict):
        matched = find_matching_results(
            all_rows,
            factor_name=str(factor_name),
            label_name=str(label_name),
            n_quantiles=int(n_quantiles),
            start_date=str(start_date),
            end_date=str(end_date),
            preprocessing_hash=str(pre_hash),
        )
        if matched:
            active = matched[0]

    status, status_detail = _missing_status(
        all_rows=all_rows,
        factor_name=str(factor_name),
        label_name=str(label_name),
        start_date=str(start_date),
        end_date=str(end_date),
        n_quantiles=int(n_quantiles),
        preprocessing_hash=str(pre_hash),
        find_matching_results=find_matching_results,
        validate_task_params=validate_task_params,
        build_task_param_context=build_task_param_context,
    )

    if isinstance(active, dict):
        active_id = str(active.get("result_id", ""))
        query_params = getattr(state, "query_params", None)
        if hasattr(query_params, "get") and str(query_params.get("result_id", "")) != active_id:
            query_params["result_id"] = active_id
        if _is_legacy_row(active):
            st.warning("当前结果为 legacy 预处理上下文。")
    else:
        st.warning(f"缺失状态: {status}")
        if status_detail:
            st.caption(status_detail)
        if st.button("去任务中心创建"):
            query_params = getattr(state, "query_params", None)
            if hasattr(query_params, "__setitem__"):
                query_params["page"] = "评估任务管理"
                query_params["task_create_type"] = "single_eval"
                query_params["task_source"] = "detail_page"
                query_params["task_factor_name"] = str(factor_name)
                query_params["task_label_name"] = str(label_name)
                query_params["task_start_date"] = str(start_date)
                query_params["task_end_date"] = str(end_date)
                query_params["task_n_quantiles"] = str(int(n_quantiles))
        return

    metrics = active.get("summary_metrics", {})
    if not isinstance(metrics, dict):
        metrics = {}

    tabs_fn = getattr(st, "tabs", None)
    if callable(tabs_fn):
        tab_overview, tab_perf, tab_adv = tabs_fn(["概览", "表现分析", "高级分析"])
    else:
        # fallback for test doubles without tabs
        tab_overview = tab_perf = tab_adv = None

    def _render_overview() -> None:
        c1, c2, c3, c4 = st.columns(4)
        render_html_markdown(c1, term_with_help("IC IR", "IC IR"))
        c1.metric("", format_metric_value("ic_ir", metrics.get("ic_ir", "")))
        render_html_markdown(c2, term_with_help("Mean IC", "Mean IC"))
        c2.metric("", format_metric_value("mean_ic", metrics.get("mean_ic", "")))
        render_html_markdown(c3, term_with_help("Spread IR", "Spread IR"))
        c3.metric("", format_metric_value("spread_ir", metrics.get("spread_ir", "")))
        render_html_markdown(c4, term_with_help("Avg Coverage", "Coverage"))
        c4.metric("", format_metric_value("avg_daily_coverage", metrics.get("avg_daily_coverage", "")))
        st.markdown(
            f"当前参数: `{factor_name}` | `{label_name}` | `{start_date}~{end_date}` | `q={int(n_quantiles)}`"
        )
        ic_ir = pd.to_numeric(metrics.get("ic_ir"), errors="coerce")
        verdict = "可用性一般"
        if pd.notna(ic_ir):
            verdict = "可用性较强" if float(ic_ir) >= 0.3 else ("可用性偏弱" if float(ic_ir) < 0.1 else "可用性一般")
        st.caption(f"判断: {verdict}")

    def _render_performance() -> None:
        artifacts = load_detail_artifacts(active)
        rolling_df = build_rolling_ic_chart_df(artifacts.get("rolling_ic"))
        quantile_df = build_quantile_returns_chart_df(artifacts.get("daily_quantile_returns"))
        spread_df = build_spread_chart_df(artifacts.get("daily_spread"))
        coverage_df = build_coverage_timeline_df(artifacts.get("daily_load_stats"))
        c1, c2 = st.columns(2)
        render_html_markdown(c1, f"**{term_with_help('Rolling IC', 'Rolling IC')}**")
        if rolling_df.empty:
            c1.info(missing_artifact_message("rolling_ic.parquet"))
        else:
            c1.line_chart(rolling_df.set_index("trade_date"))
        render_html_markdown(c2, f"**{term_with_help('Quantile Returns', 'Quantile Returns')}**")
        if quantile_df.empty:
            c2.info(missing_artifact_message("daily_quantile_returns.parquet"))
        else:
            c2.line_chart(quantile_df.set_index("trade_date"))
        c3, c4 = st.columns(2)
        render_html_markdown(c3, f"**{term_with_help('Spread', 'Spread')}**")
        if spread_df.empty:
            c3.info(missing_artifact_message("daily_spread.parquet"))
        else:
            c3.line_chart(spread_df.set_index("trade_date"))
        render_html_markdown(c4, f"**{term_with_help('Coverage Timeline', 'Coverage')}**")
        if coverage_df.empty:
            c4.info(missing_artifact_message("daily_load_stats.parquet"))
        else:
            c4.line_chart(coverage_df[["trade_date", "coverage_ratio"]].set_index("trade_date"))

    def _render_advanced() -> None:
        artifacts = load_detail_artifacts(active)
        coverage_df = build_coverage_timeline_df(artifacts.get("daily_load_stats"))
        st.markdown("**轻量 NaN/Coverage 趋势**")
        if coverage_df.empty:
            st.info("暂无 coverage 产物。")
        else:
            adv = coverage_df[["trade_date", "coverage_ratio"]].copy()
            adv["coverage_ratio_ma5"] = pd.to_numeric(adv["coverage_ratio"], errors="coerce").rolling(5, min_periods=1).mean()
            st.line_chart(adv.set_index("trade_date"))

        st.markdown("**当前因子 vs 其他因子相关性**")
        corr_fn = getattr(api, "build_factor_correlation_matrix", None)
        if not callable(corr_fn):
            st.info("相关性能力未启用。")
            return
        pre_hash_text = str(pre_hash or "").strip()
        base_scoped = [
            r
            for r in all_rows
            if isinstance(r, dict)
            and str(r.get("label_name", "")) == str(label_name)
            and int(r.get("n_quantiles", 0) or 0) == int(n_quantiles)
            and str(r.get("start_date", "")) == str(start_date)
            and str(r.get("end_date", "")) == str(end_date)
        ]
        if pre_hash_text not in {"", "any"}:
            scoped = [r for r in base_scoped if str(r.get("preprocessing_hash", "")).strip() == pre_hash_text]
        else:
            scoped: list[dict[str, object]] = []
            active_pre_hash = str(active.get("preprocessing_hash", "")).strip() if isinstance(active, dict) else ""
            if active_pre_hash:
                preferred = [r for r in base_scoped if str(r.get("preprocessing_hash", "")).strip() == active_pre_hash]
                if len({str(x.get("factor_name", "")) for x in preferred if str(x.get("factor_name", ""))}) >= 2:
                    scoped = preferred
            if not scoped:
                buckets: dict[str, list[dict[str, object]]] = {}
                for r in base_scoped:
                    key = str(r.get("preprocessing_hash", "")).strip()
                    buckets.setdefault(key, []).append(r)
                if buckets:
                    scoped = sorted(
                        buckets.values(),
                        key=lambda bucket: (
                            len({str(x.get("factor_name", "")) for x in bucket if str(x.get("factor_name", ""))}),
                            max([str(x.get("generated_at", "")) for x in bucket], default=""),
                        ),
                        reverse=True,
                    )[0]
            if len({str(x.get("factor_name", "")) for x in scoped if str(x.get("factor_name", ""))}) < 2:
                scoped = list(base_scoped)
        by_factor: dict[str, dict[str, object]] = {}
        for r in scoped:
            fname = str(r.get("factor_name", ""))
            if not fname:
                continue
            cur = by_factor.get(fname)
            if cur is None or str(r.get("generated_at", "")) > str(cur.get("generated_at", "")):
                by_factor[fname] = r
        records = list(by_factor.values())[:8]
        if len(records) < 2:
            st.info("上下文内可比较因子不足 2 个。")
            return
        artifacts_by_id = {
            str(r.get("result_id", "")): load_detail_artifacts(r)
            for r in records
            if str(r.get("result_id", ""))
        }
        corr = corr_fn(records=records, artifacts_by_id=artifacts_by_id)
        if corr.empty:
            st.info("相关性矩阵暂无数据。")
        else:
            st.dataframe(corr, use_container_width=True)

    if tab_overview is None:
        _render_overview()
        _render_performance()
        _render_advanced()
        return

    with tab_overview:
        _render_overview()
    with tab_perf:
        _render_performance()
    with tab_adv:
        _render_advanced()
