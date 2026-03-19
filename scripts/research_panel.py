from __future__ import annotations

import sys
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
from qfrf.panel.navigation import resolve_selected_result_id  # noqa: E402
from qfrf.panel.overview import SORTABLE_METRICS, build_overview_dataframe, filter_and_sort_overview  # noqa: E402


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


def main() -> None:
    st.set_page_config(page_title="Factor Research Panel", layout="wide")
    st.title("Factor Research Panel (Phase 1)")

    artifacts_root = st.sidebar.text_input("Artifacts Root", value="artifacts")
    refresh = st.sidebar.button("Refresh Index")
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

    latest = latest_factor_results(index)
    all_rows = index.get("factor_results", [])
    if not isinstance(all_rows, list):
        all_rows = []
    base_df = build_overview_dataframe(latest)

    st.subheader("总览")
    if base_df.empty:
        st.info("未发现可用 factor_result。")
        return

    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)
    sort_by = filter_col1.selectbox("排序指标", options=SORTABLE_METRICS, index=0)
    low_coverage_mode = filter_col2.selectbox(
        "低覆盖率处理",
        options=["gray", "hide", "only_low"],
        format_func=lambda x: {"gray": "灰显", "hide": "过滤掉", "only_low": "仅低覆盖"}[x],
        index=0,
    )
    min_coverage = filter_col3.number_input("Coverage阈值", min_value=0.0, max_value=1.0, value=0.8, step=0.05)
    min_valid_days = int(filter_col4.number_input("最小有效天数", min_value=0, value=0, step=1))

    factor_options = sorted({str(x) for x in base_df["factor_name"].dropna().astype(str).tolist()})
    label_options = sorted({str(x) for x in base_df["label_name"].dropna().astype(str).tolist()})
    quantile_options = sorted({int(x) for x in pd.to_numeric(base_df["n_quantiles"], errors="coerce").dropna().astype(int).tolist()})
    min_start = pd.to_datetime(base_df["start_date"], errors="coerce").min()
    max_end = pd.to_datetime(base_df["end_date"], errors="coerce").max()

    filter_col5, filter_col6, filter_col7, filter_col8 = st.columns(4)
    selected_factors = filter_col5.multiselect("因子", options=factor_options, default=[])
    selected_labels = filter_col6.multiselect("标签", options=label_options, default=[])
    selected_quantiles = filter_col7.multiselect("分组数", options=quantile_options, default=[])
    date_range = filter_col8.date_input(
        "时间区间",
        value=(min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else (),
    )
    date_start = None
    date_end = None
    if isinstance(date_range, tuple) and len(date_range) == 2:
        date_start = str(date_range[0])
        date_end = str(date_range[1])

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

    display_df = export_df.copy()
    st.dataframe(display_df.style.apply(_gray_low_coverage, axis=1), use_container_width=True, hide_index=True)
    st.subheader("总览")

    query_result_id = _query_param_result_id()
    selected_seed, options = resolve_selected_result_id(
        query_result_id=query_result_id,
        latest_rows=[r for r in latest if str(r.get("result_id", "")) in set(display_df["result_id"].astype(str).tolist())],
        all_rows=[r for r in all_rows if isinstance(r, dict)],
    )
    if not options:
        st.info("未发现可选结果。")
        return
    selected_index = options.index(selected_seed) if (selected_seed in options) else 0
    selected_result_id = st.selectbox("选择结果进入详情", options=options, index=selected_index)
    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
        st.query_params["result_id"] = str(selected_result_id)

    selected = next((r for r in all_rows if isinstance(r, dict) and str(r.get("result_id")) == str(selected_result_id)), None)
    if not isinstance(selected, dict):
        st.warning("未找到选中的结果。")
        return

    st.subheader("单结果详情")
    cols = st.columns(4)
    cols[0].metric("Factor", str(selected.get("factor_name", "")))
    cols[1].metric("Label", str(selected.get("label_name", "")))
    cols[2].metric("Date Range", f"{selected.get('start_date', '')} ~ {selected.get('end_date', '')}")
    cols[3].metric("Generated At", str(selected.get("generated_at", "")))

    m = selected.get("summary_metrics", {})
    cols2 = st.columns(6)
    cols2[0].metric("IC IR", _format_metric(m.get("ic_ir")))
    cols2[1].metric("Mean IC", _format_metric(m.get("mean_ic")))
    cols2[2].metric("Spread IR", _format_metric(m.get("spread_ir")))
    cols2[3].metric("Avg Coverage", _format_metric(m.get("avg_daily_coverage")))
    cols2[4].metric("Coverage Days", _format_metric(m.get("coverage_days")))
    cols2[5].metric("Valid Days", _format_metric(m.get("valid_days")))

    st.markdown("**历史版本**")
    versions = versions_for_group(index, str(selected.get("group_key", "")))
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
