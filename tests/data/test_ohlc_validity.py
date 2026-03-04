from __future__ import annotations

import os

import pandas as pd

from conftest import pick_sample, read_partition


def test_ohlc_validity(daily_root):
    threshold = float(os.getenv("QFRF_OHLC_BAD_RATIO_THRESHOLD", "0.001"))
    part_dirs = sorted([p for p in daily_root.glob("date=*") if p.is_dir()])
    assert part_dirs

    bad = 0
    total = 0
    for part in pick_sample(part_dirs, n=25, seed=3):
        df = read_partition(part)
        if df.empty:
            continue
        df = df.sample(n=min(len(df), 2500), random_state=13)
        total += len(df)
        valid = (
            (df["high"] >= df["low"])
            & (df["open"] >= df["low"])
            & (df["open"] <= df["high"])
            & (df["close"] >= df["low"])
            & (df["close"] <= df["high"])
        )
        bad += int((~valid).sum())

    assert total > 0
    bad_ratio = bad / total
    assert bad_ratio < threshold, f"OHLC bad ratio {bad_ratio:.6f} >= {threshold}"

