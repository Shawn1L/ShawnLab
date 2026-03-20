from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pandas as pd

from qfrf.panel.detail import (
    build_coverage_timeline_df,
    build_daily_ic_chart_df,
    build_detail_context,
    build_factor_distribution_hist_df,
    build_ic_histogram_df,
    build_quantile_returns_chart_df,
    build_rolling_ic_chart_df,
    build_spread_chart_df,
    load_detail_artifacts,
    missing_artifact_message,
)


def test_load_detail_artifacts_and_chart_frames():
    root = Path("artifacts") / f"test_panel_detail_{uuid.uuid4().hex}"
    try:
        base = root / "research" / "ret_20" / "label_fwd_5"
        base.mkdir(parents=True, exist_ok=True)
        daily_ic = pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-03"],
                "ic": [0.1, 0.2],
                "rank_ic": [0.05, 0.15],
            }
        )
        rolling_ic = pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-03"],
                "rolling_mean_ic": [0.1, 0.12],
                "rolling_mean_rank_ic": [0.05, 0.08],
            }
        )
        quantile = pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-02", "2025-01-03", "2025-01-03"],
                "quantile": [1, 2, 1, 2],
                "avg_label": [0.01, 0.02, 0.03, 0.04],
                "n": [10, 10, 10, 10],
            }
        )
        spread = pd.DataFrame({"trade_date": ["2025-01-02", "2025-01-03"], "spread_return": [0.02, 0.01]})
        factor_dist = pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-02", "2025-01-03", "2025-01-03"],
                "quantile": [1, 2, 1, 2],
                "n": [10, 12, 11, 13],
                "factor_mean": [0.1, 0.2, 0.15, 0.25],
                "factor_std": [1.0, 1.1, 1.0, 1.2],
            }
        )
        load_stats = pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-03"],
                "factor_rows": [20, 40],
                "merged_rows": [10, 20],
            }
        )
        daily_path = base / "daily_ic.parquet"
        rolling_path = base / "rolling_ic.parquet"
        quantile_path = base / "daily_quantile_returns.parquet"
        spread_path = base / "daily_spread.parquet"
        factor_dist_path = base / "factor_distribution.parquet"
        load_stats_path = base / "daily_load_stats.parquet"
        daily_ic.to_parquet(daily_path, index=False)
        rolling_ic.to_parquet(rolling_path, index=False)
        quantile.to_parquet(quantile_path, index=False)
        spread.to_parquet(spread_path, index=False)
        factor_dist.to_parquet(factor_dist_path, index=False)
        load_stats.to_parquet(load_stats_path, index=False)

        record = {
            "artifact_paths": {
                "daily_ic_parquet": str(daily_path.resolve()),
                "rolling_ic_parquet": str(rolling_path.resolve()),
                "daily_quantile_returns_parquet": str(quantile_path.resolve()),
                "daily_spread_parquet": str(spread_path.resolve()),
                "factor_distribution_parquet": str(factor_dist_path.resolve()),
                "daily_load_stats_parquet": str(load_stats_path.resolve()),
            }
        }
        artifacts = load_detail_artifacts(record)
        assert not artifacts["daily_ic"].empty
        assert not artifacts["rolling_ic"].empty
        assert not artifacts["daily_quantile_returns"].empty
        assert not artifacts["daily_spread"].empty
        assert not artifacts["factor_distribution"].empty
        assert not artifacts["daily_load_stats"].empty

        daily_chart = build_daily_ic_chart_df(artifacts["daily_ic"])
        rolling_chart = build_rolling_ic_chart_df(artifacts["rolling_ic"])
        quantile_chart = build_quantile_returns_chart_df(artifacts["daily_quantile_returns"])
        spread_chart = build_spread_chart_df(artifacts["daily_spread"])
        coverage_chart = build_coverage_timeline_df(artifacts["daily_load_stats"])
        factor_dist_chart = build_factor_distribution_hist_df(artifacts["factor_distribution"])
        ic_hist = build_ic_histogram_df(artifacts["daily_ic"], bins=5)
        assert list(daily_chart.columns) == ["trade_date", "ic", "rank_ic"]
        assert list(rolling_chart.columns) == ["trade_date", "rolling_mean_ic", "rolling_mean_rank_ic"]
        assert "Q1" in quantile_chart.columns and "Q2" in quantile_chart.columns
        assert list(spread_chart.columns) == ["trade_date", "spread_return"]
        assert {"trade_date", "sample_n", "coverage_ratio"}.issubset(set(coverage_chart.columns))
        assert coverage_chart["coverage_ratio"].tolist() == [0.5, 0.5]
        assert list(factor_dist_chart.columns) == ["quantile", "n"]
        assert {"bin", "count"}.issubset(set(ic_hist.columns))
        assert len(daily_chart) == 2
        assert len(rolling_chart) == 2
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_load_detail_artifacts_missing_paths_returns_empty():
    artifacts = load_detail_artifacts({"artifact_paths": {}})
    assert artifacts["daily_ic"].empty
    assert artifacts["rolling_ic"].empty


def test_detail_context_and_missing_message():
    ctx = build_detail_context(
        {
            "result_id": "rid",
            "group_key": "gk",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "generated_at": "2026-03-20T00:00:00Z",
        }
    )
    assert ctx["result_id"] == "rid"
    assert ctx["group_key"] == "gk"
    assert "daily_ic.parquet" in missing_artifact_message("daily_ic.parquet")
