from __future__ import annotations

from qfrf.panel.navigation import resolve_selected_result_id


def test_resolve_selected_uses_query_id_when_present():
    latest = [{"result_id": "newer"}, {"result_id": "older"}]
    all_rows = [{"result_id": "newer"}, {"result_id": "older"}]
    selected, options = resolve_selected_result_id(
        query_result_id="older",
        latest_rows=latest,
        all_rows=all_rows,
    )
    assert selected == "older"
    assert options == ["newer", "older"]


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


def test_resolve_selected_does_not_bypass_visible_scope():
    latest = [{"result_id": "visible_1"}, {"result_id": "visible_2"}]
    all_rows = latest + [{"result_id": "hidden_legacy"}]
    selected, options = resolve_selected_result_id(
        query_result_id="hidden_legacy",
        latest_rows=latest,
        all_rows=latest,
    )
    assert selected == "visible_1"
    assert options == ["visible_1", "visible_2"]


def test_resolve_selected_allows_historical_in_scope():
    latest = [{"result_id": "latest_1"}, {"result_id": "latest_2"}]
    in_scope = latest + [{"result_id": "hist_1"}]
    selected, options = resolve_selected_result_id(
        query_result_id="hist_1",
        latest_rows=latest,
        all_rows=in_scope,
    )
    assert selected == "hist_1"
    assert options[0] == "hist_1"
    assert "latest_1" in options
