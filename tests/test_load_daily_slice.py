from __future__ import annotations

import pandas as pd

from qfrf.data.api import load_daily


def test_load_daily_slice():
    start = "2025-01-06"
    end = "2025-01-17"
    symbols = ["sh.600000", "sz.000001", "sh.601398"]
    df = load_daily(symbols=symbols, start=start, end=end, fields=["open", "close", "volume"])
    assert {"date", "symbol", "open", "close", "volume"}.issubset(df.columns)

    if not df.empty:
        d = pd.to_datetime(df["date"])
        assert (d >= pd.to_datetime(start)).all()
        assert (d <= pd.to_datetime(end)).all()
        assert set(df["symbol"].unique()).issubset(set(symbols))
        assert int(df.duplicated(subset=["date", "symbol"]).sum()) == 0

