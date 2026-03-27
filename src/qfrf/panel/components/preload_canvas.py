from __future__ import annotations

from typing import Any


def render_candidate_pool_preload_canvas(
    *,
    st_module: Any,
    table_df: Any,
    filter_summary: str,
    pd_module: Any,
) -> None:
    st = st_module
    pd = pd_module
    st.markdown("### 候选池总览")
    c1, c2, c3 = st.columns(3)
    c1.metric("候选结果数", int(len(table_df)))

    coverage = pd.to_numeric(table_df.get("avg_daily_coverage"), errors="coerce")
    valid_days = pd.to_numeric(table_df.get("valid_days"), errors="coerce")
    c2.metric("平均覆盖率", f"{float(coverage.mean()):.2f}" if len(coverage) else "-")
    c3.metric("平均有效天数", f"{float(valid_days.mean()):.1f}" if len(valid_days) else "-")

    st.caption(f"筛选上下文: {filter_summary}")
    top_cols = [x for x in ["factor_name", "label_name", "ic_ir", "avg_daily_coverage", "valid_days"] if x in set(table_df.columns)]
    top_df = table_df.sort_values(by="ic_ir", ascending=False).head(5) if "ic_ir" in set(table_df.columns) else table_df.head(5)
    st.dataframe(top_df[top_cols] if top_cols else top_df, use_container_width=True, hide_index=True)

    if "factor_name" in set(top_df.columns) and "ic_ir" in set(top_df.columns):
        chart = top_df[["factor_name", "ic_ir"]].copy()
        chart["ic_ir"] = pd.to_numeric(chart["ic_ir"], errors="coerce")
        st.line_chart(chart.set_index("factor_name"))

    st.caption("从左侧选择结果查看单结果分析，或加入比较队列进入对比画布。")
