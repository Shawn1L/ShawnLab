from __future__ import annotations

import pandas as pd

from qfrf.panel.compare import (
    build_comparison_markdown,
    build_comparison_summary,
    build_metric_wide_dataframe,
    build_record_label,
    filter_compare_candidates,
)


def _rows():
    return [
        {
            "result_id": "r_a_new",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "n_quantiles": 10,
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "preprocessing_hash": "h1",
            "generated_at": "2026-03-20T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.5, "mean_ic": 0.02},
        },
        {
            "result_id": "r_b_new",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "n_quantiles": 10,
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "preprocessing_hash": "h1",
            "generated_at": "2026-03-20T09:00:00Z",
            "summary_metrics": {"ic_ir": 0.6, "mean_ic": 0.03},
        },
        {
            "result_id": "r_b_old_other_ctx",
            "factor_name": "ret_20",
            "label_name": "label_fwd_10",
            "n_quantiles": 5,
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "preprocessing_hash": "h2",
            "generated_at": "2026-03-19T09:00:00Z",
            "summary_metrics": {"ic_ir": 0.2, "mean_ic": 0.01},
        },
    ]


def test_filter_compare_candidates_respects_context_filters():
    out = filter_compare_candidates(
        _rows(),
        factor_names=["ret_10", "ret_20"],
        label_names=["label_fwd_5"],
        quantiles=[10],
        date_ranges=["2025-01-01~2025-01-31"],
        preprocessing_hashes=["h1"],
    )
    assert set(out.keys()) == {"ret_10", "ret_20"}
    assert [r["result_id"] for r in out["ret_10"]] == ["r_a_new"]
    assert [r["result_id"] for r in out["ret_20"]] == ["r_b_new"]


def test_build_metric_wide_dataframe_and_summary_and_markdown():
    rows = _rows()[:2]
    artifacts = {
        "r_a_new": {
            "rolling_ic": pd.DataFrame(
                {"trade_date": ["2025-01-02", "2025-01-03"], "rolling_mean_ic": [0.1, 0.2]}
            ),
            "daily_spread": pd.DataFrame(),
            "daily_load_stats": pd.DataFrame(),
        },
        "r_b_new": {
            "rolling_ic": pd.DataFrame(
                {"trade_date": ["2025-01-02", "2025-01-03"], "rolling_mean_ic": [0.3, 0.4]}
            ),
            "daily_spread": pd.DataFrame(),
            "daily_load_stats": pd.DataFrame(),
        },
    }
    wide = build_metric_wide_dataframe(rows, artifacts, metric_key="rolling_mean_ic")
    assert {"trade_date", "ret_10", "ret_20"}.issubset(set(wide.columns))
    summary = build_comparison_summary(rows)
    assert len(summary) == 2
    assert "result_id" in summary.columns
    label = build_record_label(rows[0])
    assert "r_a_new" in label
    md = build_comparison_markdown(records=rows, metric_key="rolling_mean_ic", axis_mode="统一Y轴")
    assert "Multi-Factor Comparison Report" in md
