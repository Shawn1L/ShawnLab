from __future__ import annotations

import pandas as pd


def test_calendar_monotonic(calendar_path):
    assert calendar_path.exists(), "calendar.parquet missing"
    cal = pd.read_parquet(calendar_path)
    assert "date" in cal.columns
    dates = pd.to_datetime(cal["date"], errors="coerce").dropna().reset_index(drop=True)
    assert dates.is_monotonic_increasing, "calendar must be monotonic increasing"
    assert dates.duplicated().sum() == 0, "calendar has duplicate dates"

