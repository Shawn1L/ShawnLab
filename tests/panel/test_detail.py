from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pandas as pd

from qfrf.panel.detail import (
    build_daily_ic_chart_df,
    build_detail_context,
    build_rolling_ic_chart_df,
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
        daily_path = base / "daily_ic.parquet"
        rolling_path = base / "rolling_ic.parquet"
        daily_ic.to_parquet(daily_path, index=False)
        rolling_ic.to_parquet(rolling_path, index=False)

        record = {
            "artifact_paths": {
                "daily_ic_parquet": str(daily_path.resolve()),
                "rolling_ic_parquet": str(rolling_path.resolve()),
            }
        }
        artifacts = load_detail_artifacts(record)
        assert not artifacts["daily_ic"].empty
        assert not artifacts["rolling_ic"].empty

        daily_chart = build_daily_ic_chart_df(artifacts["daily_ic"])
        rolling_chart = build_rolling_ic_chart_df(artifacts["rolling_ic"])
        assert list(daily_chart.columns) == ["trade_date", "ic", "rank_ic"]
        assert list(rolling_chart.columns) == ["trade_date", "rolling_mean_ic", "rolling_mean_rank_ic"]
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
