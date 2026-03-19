from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.research.quantile import compute_daily_spread, summarize_quantile_returns


def test_daily_spread_marks_missing_top_quantile():
    daily_qret = pd.DataFrame(
        {
            "trade_date": ["2025-01-02", "2025-01-02", "2025-01-03", "2025-01-03"],
            "quantile": [1, 10, 1, 8],
            "avg_label": [0.01, 0.03, 0.02, 0.025],
            "n": [100, 100, 100, 100],
        }
    )
    spread = compute_daily_spread(daily_qret, top_quantile=10, bottom_quantile=1)

    assert len(spread) == 2
    day1 = spread[spread["trade_date"] == "2025-01-02"].iloc[0]
    day2 = spread[spread["trade_date"] == "2025-01-03"].iloc[0]

    assert bool(day1["spread_available"]) is True
    assert day1["spread_status"] == "ok"
    assert abs(float(day1["spread_return"]) - 0.02) < 1e-12

    assert bool(day2["spread_available"]) is False
    assert day2["spread_status"] == "missing_top_quantile"
    assert np.isnan(float(day2["spread_return"]))

    summary = summarize_quantile_returns(daily_qret, spread)
    assert summary["spread_valid_days"] == 1
    assert summary["spread_unavailable_days"] == 1
    assert summary["spread_status_counts"]["missing_top_quantile"] == 1

