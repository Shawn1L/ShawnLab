from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.labels.builder import compute_forward_labels


def test_compute_forward_labels_basic():
    dates = pd.date_range("2025-01-01", periods=12, freq="B")
    df = pd.DataFrame(
        {
            "trade_date": list(dates),
            "ts_code": ["sh.600000"] * len(dates),
            "adj_close": np.arange(10.0, 22.0, 1.0),
        }
    )
    out = compute_forward_labels(df, horizons=[5, 10])

    row0 = out.iloc[0]
    expected_5 = df.iloc[5]["adj_close"] / df.iloc[0]["adj_close"] - 1.0
    expected_10 = df.iloc[10]["adj_close"] / df.iloc[0]["adj_close"] - 1.0
    assert abs(row0["label_fwd_5"] - expected_5) < 1e-12
    assert abs(row0["label_fwd_10"] - expected_10) < 1e-12

    assert pd.isna(out.iloc[-1]["label_fwd_5"])
    assert pd.isna(out.iloc[-1]["label_fwd_10"])

