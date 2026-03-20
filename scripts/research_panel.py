from __future__ import annotations

import sys
from datetime import UTC, datetime
import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.panel.artifact_index import (  # noqa: E402
    latest_factor_results,
    load_factor_result_index,
    versions_for_group,
)
from qfrf.panel.compare import (  # noqa: E402
    build_comparison_markdown,
    build_comparison_summary,
    build_metric_wide_dataframe,
    build_record_label,
    filter_compare_candidates,
)
from qfrf.panel.detail import (  # noqa: E402
    build_daily_ic_chart_df,
    build_detail_context,
    build_coverage_timeline_df,
    build_factor_distribution_hist_df,
    build_ic_histogram_df,
    build_quantile_returns_chart_df,
    build_rolling_ic_chart_df,
    build_spread_chart_df,
    load_detail_artifacts,
    missing_artifact_message,
)
from qfrf.panel.navigation import resolve_selected_result_id  # noqa: E402
from qfrf.panel.overview import (  # noqa: E402
    SORTABLE_METRICS,
    build_overview_chart_data,
    build_overview_dataframe,
    filter_and_sort_overview,
)
from qfrf.panel.params import available_param_options, build_missing_result_hint, find_matching_results  # noqa: E402
from qfrf.panel.state import OVERVIEW_QUERY_KEYS, build_overview_query_params, read_overview_state_from_query  # noqa: E402
from qfrf.panel.tasks import TaskCenter  # noqa: E402


_TASK_CENTERS: dict[str, TaskCenter] = {}


def _format_metric(v) -> str:
    if v is None:
        return ""
    try:
        return f"{float(v):.6f}"
    except Exception:
        return str(v)


def _query_param_result_id() -> str | None:
    qp = st.query_params
    v = qp.get("result_id")
    if v is None:
        return None
    if isinstance(v, list):
        return str(v[0]) if v else None
    return str(v)


def _sync_overview_query_params(state: dict[str, object]) -> None:
    desired = build_overview_query_params(state)
    qp = st.query_params
    for k in OVERVIEW_QUERY_KEYS:
        if k in qp and k not in desired:
            del qp[k]
    for k, v in desired.items():
        if str(qp.get(k, "")) != str(v):
            qp[k] = str(v)


def _task_center_for_root(artifacts_root: str) -> TaskCenter:
    key = str(Path(str(artifacts_root)).resolve())
    center = _TASK_CENTERS.get(key)
    if center is None:
        center = TaskCenter(store_dir=Path(key) / "panel" / "task_center", max_concurrent=2)
        _TASK_CENTERS[key] = center
    return center


def _stable_suffix(payload: dict[str, object]) -> str:
    raw = "|".join([f"{k}={payload[k]}" for k in sorted(payload.keys())])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


def _submit_single_eval_task(
    center: TaskCenter,
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    artifacts_root: str,
    min_samples_per_day: int = 30,
) -> tuple[dict[str, object], str | None]:
    params = {
        "factor_name": str(factor_name),
        "label_name": str(label_name),
        "start_date": str(start_date),
        "end_date": str(end_date),
        "n_quantiles": int(n_quantiles),
        "min_samples_per_day": int(min_samples_per_day),
    }
    out_dir = (
        Path(str(artifacts_root))
        / "research"
        / str(factor_name)
        / str(label_name)
        / f"{start_date}_{end_date}_q{int(n_quantiles)}_{_stable_suffix(params)}"
    )
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "evaluate_factor.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--factor-name",
        str(factor_name),
        "--label-name",
        str(label_name),
        "--quantiles",
        str(int(n_quantiles)),
        "--min-samples-per-day",
        str(int(min_samples_per_day)),
        "--out-dir",
        str(out_dir),
    ]
    return center.submit_task(
        task_type="single_eval",
        params=params,
        command=command,
        artifact_path=str((out_dir / "summary.json").resolve()),
    )


def _submit_batch_eval_task(
    center: TaskCenter,
    *,
    factor_names: list[str],
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    artifacts_root: str,
    min_samples_per_day: int = 30,
) -> tuple[dict[str, object], str | None]:
    params = {
        "factor_names": sorted([str(x) for x in factor_names]),
        "label_name": str(label_name),
        "start_date": str(start_date),
        "end_date": str(end_date),
        "n_quantiles": int(n_quantiles),
        "min_samples_per_day": int(min_samples_per_day),
    }
    suffix = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(str(artifacts_root)) / "research_batch" / f"{label_name}_{start_date}_{end_date}_{suffix}"
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "evaluate_factor_range.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--factor-names",
        ",".join(sorted([str(x) for x in factor_names])),
        "--label-name",
        str(label_name),
        "--quantiles",
        str(int(n_quantiles)),
        "--min-samples-per-day",
        str(int(min_samples_per_day)),
        "--out-dir",
        str(out_dir),
    ]
    return center.submit_task(
        task_type="batch_eval",
        params=params,
        command=command,
        artifact_path=str((out_dir / "factor_summary.csv").resolve()),
    )


def _submit_coverage_task(
    center: TaskCenter,
    *,
    start_date: str,
    end_date: str,
    artifacts_root: str,
) -> tuple[dict[str, object], str | None]:
    params = {
        "start_date": str(start_date),
        "end_date": str(end_date),
    }
    out_json = Path(str(artifacts_root)) / "reports" / f"factor_nan_coverage_report_{start_date}_{end_date}.json"
    out_csv = Path(str(artifacts_root)) / "reports" / f"factor_nan_coverage_report_{start_date}_{end_date}.csv"
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "audit" / "factor_nan_coverage_report.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--out-json",
        str(out_json),
        "--out-csv",
        str(out_csv),
    ]
    return center.submit_task(
        task_type="coverage_report",
        params=params,
        command=command,
        artifact_path=str(out_json.resolve()),
    )


def _render_task_center(center: TaskCenter) -> None:
    st.subheader("任务中心")
    ctl1, ctl2 = st.columns(2)
    max_c = int(ctl1.number_input("并发上限", min_value=1, max_value=8, value=int(center.max_concurrent), step=1))
    center.set_max_concurrent(max_c)
    if ctl2.button("刷新任务状态"):
        center.tick()
    rows = center.list_tasks()
    if not rows:
        st.info("暂无任务。")
        return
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
    st.dataframe(table, use_container_width=True, hide_index=True)
    options = [str(r.get("task_id", "")) for r in rows if str(r.get("task_id", ""))]
    if not options:
        return
    selected_task_id = st.selectbox("查看任务详情", options=options, index=0)
    task = center.get_task(selected_task_id)
    if not isinstance(task, dict):
        return
    detail_df = pd.DataFrame(
        [{"key": k, "value": str(v)} for k, v in task.items() if k not in {"params", "command"}]
        + [
            {"key": "params", "value": str(task.get("params", {}))},
            {"key": "command", "value": " ".join([str(x) for x in task.get("command", [])])},
        ]
    )
    st.dataframe(detail_df, use_container_width=True, hide_index=True)
    st.markdown("**最近日志**")
    st.code(center.read_task_log(selected_task_id, max_lines=120) or "(empty)")
    if st.button("重试该任务"):
        retried = center.retry_task(selected_task_id)
        if isinstance(retried, dict):
            st.info(f"已创建重试任务: {retried.get('task_id')}")
            center.tick()
        else:
            st.warning("重试失败：未找到任务。")


def _render_multi_factor_compare(index: dict[str, object], all_rows: list[dict[str, object]]) -> None:
    st.subheader("多因子比较")
    latest = latest_factor_results(index)
    if not latest:
        st.info("暂无可比较结果。")
        return
    latest_df = pd.DataFrame(latest)
    if latest_df.empty or "factor_name" not in latest_df.columns:
        st.info("暂无可比较结果。")
        return
    factor_options = sorted({str(x) for x in latest_df["factor_name"].dropna().astype(str).tolist()})
    if len(factor_options) < 2:
        st.warning("可比较因子少于 2 个。")
        return
    factor_best_ic_ir: dict[str, float] = {}
    for r in latest:
        if not isinstance(r, dict):
            continue
        factor = str(r.get("factor_name", ""))
        if not factor:
            continue
        metrics = r.get("summary_metrics", {})
        if not isinstance(metrics, dict):
            metrics = {}
        score = pd.to_numeric(metrics.get("ic_ir"), errors="coerce")
        if pd.isna(score):
            continue
        cur = factor_best_ic_ir.get(factor)
        if cur is None or float(score) > float(cur):
            factor_best_ic_ir[factor] = float(score)
    default_factors = [
        x[0]
        for x in sorted(factor_best_ic_ir.items(), key=lambda kv: kv[1], reverse=True)
        if str(x[0]) in set(factor_options)
    ][:4]
    if len(default_factors) < 2:
        default_factors = factor_options[: min(4, len(factor_options))]
    selected_factors = st.multiselect("比较因子（2-6）", options=factor_options, default=default_factors)
    selected_factors = [str(x) for x in selected_factors if str(x)]
    if len(selected_factors) < 2:
        st.warning("请至少选择 2 个因子。")
        return
    if len(selected_factors) > 6:
        st.warning("最多比较 6 个因子，已按前 6 个处理。")
        selected_factors = selected_factors[:6]
    primary_factor = st.selectbox("主因子（高亮）", options=selected_factors, index=0)

    scope_rows = [r for r in all_rows if isinstance(r, dict) and str(r.get("factor_name", "")) in set(selected_factors)]
    label_options = sorted({str(r.get("label_name", "")) for r in scope_rows if str(r.get("label_name", ""))})
    quantile_options = sorted({int(r.get("n_quantiles", 0) or 0) for r in scope_rows if int(r.get("n_quantiles", 0) or 0) > 0})
    date_range_options = sorted({f"{r.get('start_date','')}~{r.get('end_date','')}" for r in scope_rows if str(r.get("start_date", ""))})
    preprocessing_options = sorted({str(r.get("preprocessing_hash", "")) for r in scope_rows if str(r.get("preprocessing_hash", ""))})
    f1, f2, f3, f4 = st.columns(4)
    filter_labels = f1.multiselect("标签过滤", options=label_options, default=[])
    filter_quantiles = f2.multiselect("分组数过滤", options=quantile_options, default=[])
    filter_dates = f3.multiselect("区间过滤", options=date_range_options, default=[])
    filter_pre = f4.multiselect("预处理Hash过滤", options=preprocessing_options, default=[])

    metric_col1, metric_col2 = st.columns(2)
    metric_key = metric_col1.selectbox(
        "比较指标",
        options=["rolling_mean_ic", "spread_return", "coverage_ratio"],
        index=0,
        format_func=lambda x: {
            "rolling_mean_ic": "Rolling IC",
            "spread_return": "Spread Return",
            "coverage_ratio": "Coverage Ratio",
        }[x],
    )
    axis_mode = metric_col2.selectbox("Y轴模式", options=["统一Y轴", "独立Y轴"], index=0)

    candidates = filter_compare_candidates(
        [r for r in all_rows if isinstance(r, dict)],
        factor_names=selected_factors,
        label_names=[str(x) for x in filter_labels],
        quantiles=[int(x) for x in filter_quantiles],
        date_ranges=[str(x) for x in filter_dates],
        preprocessing_hashes=[str(x) for x in filter_pre],
    )

    selected_records: list[dict[str, object]] = []
    st.markdown("**结果选择**")
    for factor in selected_factors:
        options = candidates.get(str(factor), [])
        if not options:
            st.warning(f"{factor}: 当前过滤条件下无可选结果。")
            continue
        label_map = {build_record_label(r): str(r.get("result_id", "")) for r in options if str(r.get("result_id", ""))}
        labels = list(label_map.keys())
        chosen_label = st.selectbox(f"{factor} 选择版本", options=labels, index=0)
        chosen_id = label_map.get(chosen_label, "")
        rec = next((r for r in options if str(r.get("result_id", "")) == str(chosen_id)), options[0])
        selected_records.append(rec)
    if len(selected_records) < 2:
        st.warning("有效比较结果不足 2 条，请调整筛选。")
        return

    summary_df = build_comparison_summary(selected_records)
    if "factor_name" in summary_df.columns:
        summary_df["is_primary"] = summary_df["factor_name"].astype(str) == str(primary_factor)
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    artifacts_by_id: dict[str, dict[str, pd.DataFrame]] = {}
    for rec in selected_records:
        rid = str(rec.get("result_id", ""))
        artifacts_by_id[rid] = load_detail_artifacts(rec)
    wide = build_metric_wide_dataframe(selected_records, artifacts_by_id, metric_key=metric_key)
    st.markdown("**比较图表**")
    if wide.empty or len(wide.columns) <= 1:
        st.info("当前指标无可绘制数据。")
    else:
        if str(primary_factor) in set(wide.columns):
            wide = wide.rename(columns={str(primary_factor): f"★ {primary_factor}"})
        if axis_mode == "统一Y轴":
            st.line_chart(wide.set_index("trade_date"))
        else:
            series_cols = [c for c in wide.columns if c != "trade_date"]
            cols = st.columns(min(3, max(1, len(series_cols))))
            for idx, c in enumerate(series_cols):
                sub = wide[["trade_date", c]].dropna(subset=["trade_date"])
                if sub.empty:
                    continue
                is_primary_series = str(c) in {str(primary_factor), f"★ {primary_factor}"}
                title = f"★ {c}" if is_primary_series and not str(c).startswith("★ ") else str(c)
                cols[idx % len(cols)].markdown(f"**{title}**")
                cols[idx % len(cols)].line_chart(sub.set_index("trade_date"))

    st.markdown("**导出**")
    summary_csv = summary_df.to_csv(index=False).encode("utf-8-sig")
    metric_csv = wide.to_csv(index=False).encode("utf-8-sig")
    report_md = build_comparison_markdown(records=selected_records, metric_key=metric_key, axis_mode=axis_mode).encode("utf-8")
    out1, out2, out3 = st.columns(3)
    out1.download_button("导出比较摘要CSV", data=summary_csv, file_name="multi_factor_compare_summary.csv", mime="text/csv")
    out2.download_button("导出序列CSV", data=metric_csv, file_name="multi_factor_compare_series.csv", mime="text/csv")
    out3.download_button("导出比较报告MD", data=report_md, file_name="multi_factor_compare_report.md", mime="text/markdown")


def main() -> None:
    st.set_page_config(page_title="Factor Research Panel", layout="wide")
    st.title("Factor Research Panel (Phase 4)")

    artifacts_root = st.sidebar.text_input("Artifacts Root", value="artifacts")
    refresh = st.sidebar.button("Refresh Index")
    task_center = _task_center_for_root(artifacts_root)
    task_center.tick()
    index = load_factor_result_index(artifacts_root=artifacts_root, refresh=refresh)

    stats = index.get("stats", {})
    st.caption(
        "发现结果: "
        f"factor_results={stats.get('factor_result_count', 0)}, "
        f"batch_summaries={stats.get('batch_summary_count', 0)}, "
        f"coverage_reports={stats.get('coverage_report_count', 0)}, "
        f"backtests={stats.get('backtest_count', 0)} | "
        f"index_generated_at={index.get('generated_at_utc', '')}"
    )
    page = st.selectbox("页面", options=["总览与详情", "多因子比较", "任务中心"], index=0)
    if page == "多因子比较":
        rows = index.get("factor_results", [])
        if not isinstance(rows, list):
            rows = []
        _render_multi_factor_compare(index, [r for r in rows if isinstance(r, dict)])
        return
    if page == "任务中心":
        _render_task_center(task_center)
        return

    latest = latest_factor_results(index)
    all_rows = index.get("factor_results", [])
    if not isinstance(all_rows, list):
        all_rows = []
    base_df = build_overview_dataframe(latest)

    st.subheader("总览")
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

    chart_col1, chart_col2 = st.columns(2)
    factor_bar, scatter = build_overview_chart_data(table, sort_by=sort_by)
    chart_col1.markdown("**Top 因子摘要**")
    if factor_bar.empty:
        chart_col1.info("无可用数据")
    else:
        chart_col1.bar_chart(factor_bar.set_index("factor_name")["score"])
    chart_col2.markdown("**覆盖率 vs IC_IR**")
    if scatter.empty:
        chart_col2.info("无可用数据")
    else:
        chart_col2.scatter_chart(scatter, x="avg_daily_coverage", y="ic_ir")

    display_df = export_df.copy()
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
    default_factor = str(selected.get("factor_name", ""))
    default_label = str(selected.get("label_name", ""))
    default_nq = int(selected.get("n_quantiles", 0) or 0)
    default_pre_hash = str(selected.get("preprocessing_hash", ""))
    param_cols = st.columns(5)
    chosen_factor = param_cols[0].selectbox(
        "参数: 因子",
        options=param_options["factor_name"] or [default_factor],
        index=(param_options["factor_name"].index(default_factor) if default_factor in param_options["factor_name"] else 0),
    )
    chosen_label = param_cols[1].selectbox(
        "参数: 标签",
        options=param_options["label_name"] or [default_label],
        index=(param_options["label_name"].index(default_label) if default_label in param_options["label_name"] else 0),
    )
    chosen_nq = int(
        param_cols[2].selectbox(
            "参数: 分组数",
            options=param_options["n_quantiles"] or [default_nq],
            index=(param_options["n_quantiles"].index(default_nq) if default_nq in param_options["n_quantiles"] else 0),
        )
    )
    pre_hash_options = ["any"] + [h for h in param_options["preprocessing_hash"] if h]
    chosen_pre_hash = param_cols[3].selectbox(
        "参数: 预处理Hash",
        options=pre_hash_options,
        index=(pre_hash_options.index(default_pre_hash) if default_pre_hash in pre_hash_options else 0),
    )
    current_start = pd.to_datetime(str(selected.get("start_date", "")), errors="coerce")
    current_end = pd.to_datetime(str(selected.get("end_date", "")), errors="coerce")
    chosen_date_range = param_cols[4].date_input(
        "参数: 时间区间",
        value=(
            current_start.date() if pd.notna(current_start) else pd.Timestamp("2025-01-01").date(),
            current_end.date() if pd.notna(current_end) else pd.Timestamp("2025-12-31").date(),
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
    if params_changed:
        matched = find_matching_results(
            param_scope_rows,
            factor_name=chosen_factor,
            label_name=chosen_label,
            n_quantiles=chosen_nq,
            start_date=chosen_start,
            end_date=chosen_end,
            preprocessing_hash=chosen_pre_hash,
        )
        if not matched:
            st.warning("未找到匹配参数结果。")
            st.code(
                build_missing_result_hint(
                    factor_name=chosen_factor,
                    label_name=chosen_label,
                    start_date=chosen_start,
                    end_date=chosen_end,
                    n_quantiles=chosen_nq,
                )
            )
            if st.button("创建评估任务（当前参数）"):
                task, reused = _submit_single_eval_task(
                    task_center,
                    factor_name=chosen_factor,
                    label_name=chosen_label,
                    start_date=chosen_start,
                    end_date=chosen_end,
                    n_quantiles=int(chosen_nq),
                    artifacts_root=artifacts_root,
                )
                if reused == "running":
                    st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
                elif reused == "success":
                    st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
                else:
                    st.info(f"已创建评估任务: {task.get('task_id')}")
                task_center.tick()
        else:
            current_id = str(selected.get("result_id", ""))
            selected = next((r for r in matched if str(r.get("result_id", "")) == current_id), matched[0])
            selected_result_id = str(selected.get("result_id", selected_result_id))
            if str(st.query_params.get("result_id", "")) != str(selected_result_id):
                st.query_params["result_id"] = str(selected_result_id)

    if st.button("发起单因子评估（当前详情参数）"):
        task, reused = _submit_single_eval_task(
            task_center,
            factor_name=str(selected.get("factor_name", "")),
            label_name=str(selected.get("label_name", "")),
            start_date=str(selected.get("start_date", "")),
            end_date=str(selected.get("end_date", "")),
            n_quantiles=int(selected.get("n_quantiles", 0) or 10),
            artifacts_root=artifacts_root,
            min_samples_per_day=int(selected.get("summary_metrics", {}).get("min_samples_per_day", 30) or 30)
            if isinstance(selected.get("summary_metrics", {}), dict)
            else 30,
        )
        if reused == "running":
            st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
        elif reused == "success":
            st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
        else:
            st.info(f"已创建评估任务: {task.get('task_id')}")
        task_center.tick()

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

    st.markdown("**核心摘要卡片**")
    cols2 = st.columns(6)
    cols2[0].metric("IC IR", _format_metric(m.get("ic_ir")))
    cols2[1].metric("Mean IC", _format_metric(m.get("mean_ic")))
    cols2[2].metric("Spread IR", _format_metric(m.get("spread_ir")))
    cols2[3].metric("Avg Coverage", _format_metric(m.get("avg_daily_coverage")))
    cols2[4].metric("Coverage Days", _format_metric(m.get("coverage_days")))
    cols2[5].metric("Valid Days", _format_metric(m.get("valid_days")))

    artifacts = load_detail_artifacts(selected)
    daily_ic_df = build_daily_ic_chart_df(artifacts["daily_ic"])
    rolling_ic_df = build_rolling_ic_chart_df(artifacts["rolling_ic"])
    quantile_df = build_quantile_returns_chart_df(artifacts["daily_quantile_returns"])
    spread_df = build_spread_chart_df(artifacts["daily_spread"])
    coverage_df = build_coverage_timeline_df(artifacts["daily_load_stats"])
    factor_dist_hist = build_factor_distribution_hist_df(artifacts["factor_distribution"])
    ic_hist_df = build_ic_histogram_df(artifacts["daily_ic"])

    chart_col1, chart_col2 = st.columns(2)
    chart_col1.markdown("**Daily IC / Rank IC**")
    if daily_ic_df.empty:
        chart_col1.info(missing_artifact_message("daily_ic.parquet"))
    else:
        chart_col1.line_chart(daily_ic_df.set_index("trade_date"))
    chart_col2.markdown("**Rolling IC**")
    if rolling_ic_df.empty:
        chart_col2.info(missing_artifact_message("rolling_ic.parquet"))
    else:
        chart_col2.line_chart(rolling_ic_df.set_index("trade_date"))

    chart_col3, chart_col4 = st.columns(2)
    chart_col3.markdown("**Quantile Returns**")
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
    chart_col5.markdown("**Coverage Timeline**")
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


if __name__ == "__main__":
    main()
