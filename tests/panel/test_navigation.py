from __future__ import annotations

from qfrf.panel.navigation import resolve_selected_result_id


def test_resolve_selected_uses_query_id_when_present():
    latest = [{"result_id": "newer"}]
    all_rows = [{"result_id": "newer"}, {"result_id": "older"}]
    selected, options = resolve_selected_result_id(
        query_result_id="older",
        latest_rows=latest,
        all_rows=all_rows,
    )
    assert selected == "older"
    assert options[0] == "older"
    assert "newer" in options


def test_resolve_selected_falls_back_to_latest():
    latest = [{"result_id": "latest_1"}, {"result_id": "latest_2"}]
    all_rows = latest
    selected, options = resolve_selected_result_id(
        query_result_id="missing",
        latest_rows=latest,
        all_rows=all_rows,
    )
    assert selected == "latest_1"
    assert options == ["latest_1", "latest_2"]

