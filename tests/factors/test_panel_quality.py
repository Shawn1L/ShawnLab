from __future__ import annotations

import pandas as pd

from qfrf.factors.panel import summarize_panel_quality


def test_summarize_panel_quality_outputs_missing_ratio_and_dups():
    df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["sh.600000", "sh.600000"],
            "open": [1.0, None],
            "high": [1.1, 1.2],
            "low": [0.9, 1.0],
            "close": [1.0, 1.1],
            "preclose": [0.95, 1.0],
            "volume": [1000, 1100],
            "amount": [10000, 12000],
            "adj_factor": [None, 1.0],
        }
    )
    report = summarize_panel_quality(df)
    assert report["rows"] == 2
    assert report["duplicate_keys"] == 1
    assert "adj_factor" in report["missing_ratio"]
    assert report["missing_ratio"]["adj_factor"] == 0.5

