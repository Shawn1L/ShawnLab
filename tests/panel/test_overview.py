from __future__ import annotations

from qfrf.panel.overview import build_overview_chart_data, build_overview_dataframe, filter_and_sort_overview


def _rows():
    return [
        {
            "result_id": "r1",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "generated_at": "2026-03-19T10:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.5,
                "mean_ic": 0.05,
                "spread_ir": 0.3,
                "monotonicity_score": 0.8,
                "avg_daily_coverage": 0.9,
                "coverage_days": 20,
                "valid_days": 18,
            },
        },
        {
            "result_id": "r2",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "n_quantiles": 5,
            "generated_at": "2026-03-19T11:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.2,
                "mean_ic": 0.02,
                "spread_ir": 0.1,
                "monotonicity_score": 0.4,
                "avg_daily_coverage": 0.6,
                "coverage_days": 18,
                "valid_days": 10,
            },
        },
    ]


def test_default_sort_by_ic_ir_desc():
    df = build_overview_dataframe(_rows())
    out = filter_and_sort_overview(df, sort_by="ic_ir")
    assert out["result_id"].tolist() == ["r1", "r2"]


def test_filters_and_low_coverage_hide():
    df = build_overview_dataframe(_rows())
    out = filter_and_sort_overview(
        df,
        sort_by="mean_ic",
        factor_names=["ret_10", "ret_20"],
        label_names=["label_fwd_5"],
        quantiles=[5, 10],
        date_start="2025-02-01",
        date_end="2025-02-28",
        min_coverage=0.5,
        min_valid_days=5,
        low_coverage_mode="hide",
    )
    assert out["result_id"].tolist() == ["r2"]
    assert bool(out.iloc[0]["low_coverage"]) is False


def test_low_coverage_only_mode():
    df = build_overview_dataframe(_rows())
    out = filter_and_sort_overview(
        df,
        sort_by="avg_daily_coverage",
        min_coverage=0.8,
        low_coverage_mode="only_low",
    )
    assert out["result_id"].tolist() == ["r2"]
    assert bool(out.iloc[0]["low_coverage"]) is True


def test_build_overview_chart_data():
    df = build_overview_dataframe(_rows())
    filtered = filter_and_sort_overview(df, sort_by="ic_ir")
    factor_bar, scatter = build_overview_chart_data(filtered, sort_by="ic_ir")
    assert not factor_bar.empty
    assert "factor_name" in factor_bar.columns
    assert "score" in factor_bar.columns
    assert not scatter.empty
    assert {"avg_daily_coverage", "ic_ir"}.issubset(set(scatter.columns))
