from __future__ import annotations

from typing import Any, Callable


def _column_caption(col: Any, text: str) -> None:
    fn = getattr(col, "caption", None)
    if callable(fn):
        fn(text)
        return
    md = getattr(col, "markdown", None)
    if callable(md):
        md(text)


def render_analysis_context_strip(
    *,
    st_module: Any,
    date_range_text: str,
    candidate_count: int,
    index_time_text: str,
    view_summary: str,
) -> None:
    st = st_module
    st.markdown("`analysis-context-strip`")
    cols = st.columns(4)
    _column_caption(cols[0], f"数据范围: {date_range_text}")
    _column_caption(cols[1], f"候选数: {int(candidate_count)}")
    _column_caption(cols[2], f"索引时间: {index_time_text}")
    _column_caption(cols[3], f"视图: {view_summary}")


def render_analysis_toolbar_strip(*, st_module: Any) -> None:
    st_module.markdown("`analysis-toolbar-strip`")


def render_analysis_workspace_shell(
    *,
    st_module: Any,
    render_left: Callable[[Any], None],
    render_right: Callable[[Any], None],
) -> None:
    try:
        left_col, right_col = st_module.columns([3, 2])
    except Exception:
        left_col, right_col = st_module.columns(2)
    render_left(left_col)
    render_right(right_col)
