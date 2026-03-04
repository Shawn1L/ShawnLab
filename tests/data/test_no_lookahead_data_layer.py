from __future__ import annotations

import pandas as pd

from conftest import pick_sample
from qfrf.data.api import get_universe, load_daily


def test_no_lookahead_data_layer(universe_root):
    uni_files = sorted(universe_root.glob("date=*.parquet"))
    assert uni_files, "universe files missing"

    for uni_file in pick_sample(uni_files, n=5, seed=5):
        date_str = uni_file.stem.split("=", 1)[1]
        date_ts = pd.to_datetime(date_str)
        universe = get_universe(date_str)
        if not universe:
            continue

        sample_symbols = sorted(universe)[:20]
        hist = load_daily(sample_symbols, start="1990-01-01", end=date_str, fields=["close"])
        assert not hist.empty, f"universe on {date_str} but no history returned"

        sym_in_hist = set(hist["symbol"].astype(str).unique().tolist()) if "symbol" in hist.columns else set()
        missing = sorted(set(sample_symbols) - sym_in_hist)
        assert not missing, f"symbols missing history up to {date_str}: {missing[:5]}"

        max_dates = hist.groupby("symbol", as_index=False)["date"].max()
        max_dates["date"] = pd.to_datetime(max_dates["date"])
        bad = max_dates[max_dates["date"] > date_ts]
        assert bad.empty, f"lookahead detected for {len(bad)} symbols on {date_str}"

        future = load_daily(sample_symbols, start=(date_ts + pd.Timedelta(days=1)), end=(date_ts + pd.Timedelta(days=5)))
        if not future.empty:
            assert (pd.to_datetime(future["date"]) > date_ts).all()
