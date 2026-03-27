from __future__ import annotations

from qfrf.panel.components.analysis_workspace import (
    render_analysis_context_strip,
    render_analysis_toolbar_strip,
    render_analysis_workspace_shell,
)
from qfrf.panel.pages.analysis_page import resolve_analysis_workspace_mode


class _FakeColumn:
    def __init__(self, st: "_FakeSt"):
        self._st = st

    def caption(self, body: str) -> None:
        self._st.captions.append(str(body))

    def markdown(self, body: str) -> None:
        self._st.markdowns.append(str(body))


class _FakeSt:
    def __init__(self) -> None:
        self.markdowns: list[str] = []
        self.captions: list[str] = []
        self.columns_args: list[object] = []

    def columns(self, spec):
        self.columns_args.append(spec)
        if isinstance(spec, int):
            n = int(spec)
        else:
            n = len(list(spec))
        return [_FakeColumn(self) for _ in range(n)]

    def markdown(self, body: str) -> None:
        self.markdowns.append(str(body))

    def caption(self, body: str) -> None:
        self.captions.append(str(body))


def test_layout_shell_renders_context_strip_and_toolbar() -> None:
    st = _FakeSt()
    render_analysis_context_strip(
        st_module=st,
        date_range_text="2025-01-01~2025-01-31",
        candidate_count=12,
        index_time_text="2026-03-27T08:00:00Z",
        view_summary="ic_ir desc",
    )
    render_analysis_toolbar_strip(st_module=st)
    assert any("analysis-context-strip" in x for x in st.markdowns)
    assert any("analysis-toolbar-strip" in x for x in st.markdowns)


def test_layout_shell_renders_left_and_right_workspace() -> None:
    st = _FakeSt()
    called: list[str] = []
    render_analysis_workspace_shell(
        st_module=st,
        render_left=lambda col: called.append("left"),
        render_right=lambda col: called.append("right"),
    )
    assert called == ["left", "right"]
    assert st.columns_args[-1] == [3, 2]


def test_workspace_priority_is_still_driven_by_task_a_contract() -> None:
    mode, _ = resolve_analysis_workspace_mode(
        selected_result_id="r1",
        compare_queue_ids=["r1", "r2"],
        available_result_ids=["r1", "r2", "r3"],
    )
    assert mode == "compare"
