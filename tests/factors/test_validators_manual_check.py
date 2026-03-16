from __future__ import annotations

import pandas as pd

from qfrf.factors.registry import get_factor
from qfrf.factors.validators import sample_manual_recalc_check


def _panel_with_history() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=180, freq="B")
    rows = []
    for ts_code, base in [("sh.600000", 10.0), ("sz.000001", 20.0), ("sh.601398", 30.0)]:
        for i, d in enumerate(dates):
            close = base + i * 0.2
            rows.append(
                {
                    "trade_date": d,
                    "ts_code": ts_code,
                    "adj_close": close,
                    "adj_high": close * 1.02,
                    "adj_low": close * 0.98,
                    "volume": 1000 + i * 5,
                }
            )
    return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)


def test_sample_manual_recalc_check_all_passed():
    panel = _panel_with_history()
    names = [
        "ret_1",
        "ret_3",
        "ret_10",
        "ret_120",
        "volatility_5",
        "volatility_10",
        "volatility_60",
        "volume_mean_5",
        "volume_mean_20",
        "volume_std_20",
        "volume_ratio_10_60",
        "price_position_20",
        "price_position_120",
        "amplitude_5",
        "amplitude_20",
    ]

    out = panel[["trade_date", "ts_code"]].copy()
    for name in names:
        out[name] = get_factor(name).compute(panel)

    cross = out[out["trade_date"] == out["trade_date"].max()].copy()
    report = sample_manual_recalc_check(
        panel_df=panel,
        factor_df=cross,
        factor_columns=names,
        sample_size=2,
        tolerance=1e-12,
        random_state=7,
    )
    assert report["all_passed"] is True
    assert report["failed_samples"] == 0
    assert report["sample_size"] == 2
