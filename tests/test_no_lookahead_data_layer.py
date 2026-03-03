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
        for sym in sample_symbols:
            hist = load_daily([sym], start="1990-01-01", end=date_str, fields=["close"])
            assert not hist.empty, f"{sym} appears in universe on {date_str} but has no history up to date"
            max_date = pd.to_datetime(hist["date"]).max()
            assert max_date <= date_ts, f"lookahead detected for {sym}: {max_date} > {date_ts}"

        future = load_daily(sample_symbols, start=(date_ts + pd.Timedelta(days=1)), end=(date_ts + pd.Timedelta(days=5)))
        if not future.empty:
            assert (pd.to_datetime(future["date"]) > date_ts).all()

