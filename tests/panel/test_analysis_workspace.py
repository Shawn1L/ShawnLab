from __future__ import annotations

from qfrf.panel.pages.analysis_page import resolve_analysis_workspace_mode


def test_workspace_mode_preload_when_no_selected_and_no_compare() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id=None,
        compare_queue_ids=[],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "preload"
    assert compare_ids == []


def test_workspace_mode_detail_when_single_selected() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r1",
        compare_queue_ids=["r1"],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "detail"
    assert compare_ids == ["r1"]


def test_workspace_mode_compare_when_queue_has_two_valid_ids() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r1",
        compare_queue_ids=["r1", "r2"],
        available_result_ids=["r1", "r2", "r3"],
    )
    assert mode == "compare"
    assert compare_ids == ["r1", "r2"]


def test_workspace_mode_invalid_compare_queue_does_not_enter_compare() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r2",
        compare_queue_ids=["r2"],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "detail"
    assert compare_ids == ["r2"]


def test_workspace_mode_missing_when_selected_not_available_and_marked_missing() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r9",
        compare_queue_ids=[],
        available_result_ids=["r1", "r2"],
        has_missing_state=True,
    )
    assert mode == "missing"
    assert compare_ids == []
