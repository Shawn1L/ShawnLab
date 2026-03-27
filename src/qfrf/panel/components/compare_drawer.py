from __future__ import annotations

from typing import Any

import pandas as pd
from qfrf.panel.presentation import render_html_markdown, term_with_help


def _resolve_selected_records(
    *,
    selected_result_ids: list[str],
    result_row_map: dict[str, dict[str, object]],
) -> tuple[list[str], list[dict[str, object]]]:
    seen: set[str] = set()
    effective_ids: list[str] = []
    records: list[dict[str, object]] = []
    for rid_raw in selected_result_ids:
        rid = str(rid_raw or "")
        if not rid or rid in seen:
            continue
        row = result_row_map.get(rid)
        if not isinstance(row, dict):
            continue
        seen.add(rid)
        effective_ids.append(rid)
        records.append(row)
    return effective_ids, records


def render_compare_drawer(
    *,
    st: Any,
    selected_result_ids: list[str],
    result_row_map: dict[str, dict[str, object]],
    load_detail_artifacts: Any,
    build_comparison_summary: Any,
    build_metric_wide_dataframe: Any,
    build_quantile_returns_chart_df: Any,
) -> dict[str, object]:
    effective_ids, selected_records = _resolve_selected_records(
        selected_result_ids=[str(x) for x in selected_result_ids],
        result_row_map=result_row_map,
    )
    st.markdown("### 对比画布")
    if len(selected_records) < 2:
        st.info("请至少勾选 2 个结果。")
        return {
            "rendered": False,
            "reason": "insufficient_selection",
            "effective_result_ids": effective_ids,
        }
    if len(selected_records) > 6:
        st.warning("最多支持勾选 6 个结果，已按前 6 个处理。")
        selected_records = selected_records[:6]
        effective_ids = effective_ids[:6]

    summary_df = build_comparison_summary(selected_records)
    st.markdown("**核心指标对比**")
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    artifacts_by_id: dict[str, dict[str, Any]] = {}
    for rec in selected_records:
        rid = str(rec.get("result_id", ""))
        if rid:
            artifacts_by_id[rid] = load_detail_artifacts(rec)

    render_html_markdown(st, f"**{term_with_help('Rolling IC', 'Rolling IC')}**")
    rolling_wide = build_metric_wide_dataframe(
        selected_records,
        artifacts_by_id,
        metric_key="rolling_mean_ic",
    )
    if rolling_wide.empty or len(rolling_wide.columns) <= 1:
        st.info("Rolling IC 暂无可比较数据。")
    else:
        st.line_chart(rolling_wide.set_index("trade_date"))

    render_html_markdown(st, f"**{term_with_help('Quantile Returns', 'Quantile Returns')}**")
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

    render_html_markdown(st, f"**{term_with_help('Spread', 'Spread')}**")
    spread_wide = build_metric_wide_dataframe(
        selected_records,
        artifacts_by_id,
        metric_key="spread_return",
    )
    if spread_wide.empty or len(spread_wide.columns) <= 1:
        st.info("Spread 暂无可比较数据。")
    else:
        st.line_chart(spread_wide.set_index("trade_date"))

    return {
        "rendered": True,
        "reason": "rendered",
        "effective_result_ids": effective_ids,
    }
