from __future__ import annotations

from qfrf.panel.state import build_overview_query_params, parse_csv_param, parse_int_csv_param, read_overview_state_from_query


def test_parse_csv_and_int_csv():
    assert parse_csv_param("a,b,, c ") == ["a", "b", "c"]
    assert parse_int_csv_param("10, x,20") == [10, 20]


def test_read_overview_state_from_query():
    state = read_overview_state_from_query(
        {
            "sort_by": "spread_ir",
            "low_coverage_mode": "hide",
            "min_coverage": "0.75",
            "min_valid_days": "12",
            "factors": "ret_20,ret_10",
            "labels": "label_fwd_5",
            "quantiles": "5,10",
            "date_start": "2025-01-01",
            "date_end": "2025-03-31",
        }
    )
    assert state["sort_by"] == "spread_ir"
    assert state["low_coverage_mode"] == "hide"
    assert state["min_coverage"] == 0.75
    assert state["min_valid_days"] == 12
    assert state["factors"] == ["ret_20", "ret_10"]
    assert state["labels"] == ["label_fwd_5"]
    assert state["quantiles"] == [5, 10]
    assert state["date_start"] == "2025-01-01"
    assert state["date_end"] == "2025-03-31"


def test_build_overview_query_params():
    out = build_overview_query_params(
        {
            "sort_by": "ic_ir",
            "low_coverage_mode": "gray",
            "min_coverage": 0.8,
            "min_valid_days": 0,
            "factors": ["ret_20"],
            "labels": ["label_fwd_5"],
            "quantiles": [10],
            "date_start": "2025-01-01",
            "date_end": "2025-03-31",
        }
    )
    assert out["sort_by"] == "ic_ir"
    assert out["low_coverage_mode"] == "gray"
    assert out["min_coverage"] == "0.8"
    assert out["min_valid_days"] == "0"
    assert out["factors"] == "ret_20"
    assert out["labels"] == "label_fwd_5"
    assert out["quantiles"] == "10"
    assert out["date_start"] == "2025-01-01"
    assert out["date_end"] == "2025-03-31"

