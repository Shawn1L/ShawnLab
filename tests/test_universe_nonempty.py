from __future__ import annotations

import pandas as pd

from conftest import pick_sample


def test_universe_nonempty(universe_root):
    files = sorted(universe_root.glob("date=*.parquet"))
    assert files, "universe files missing"

    nonempty_days = 0
    for f in pick_sample(files, n=20, seed=4):
        df = pd.read_parquet(f)
        count = int(df["symbol"].astype(str).nunique()) if "symbol" in df.columns else 0
        if count > 0:
            nonempty_days += 1

    assert nonempty_days >= 15, f"too many empty universe days in sample: {nonempty_days}/20"

