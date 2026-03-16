from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.registry import get_factor


def _make_panel() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=180, freq="B")
    rows = []
    for ts_code, base in [("sh.600000", 10.0), ("sz.000001", 20.0)]:
        for i, d in enumerate(dates):
            close = base + i * 0.3
            rows.append(
                {
                    "trade_date": d,
                    "ts_code": ts_code,
                    "adj_close": close,
                    "adj_high": close * 1.02,
                    "adj_low": close * 0.98,
                    "high": close * 1.03,
                    "low": close * 0.97,
                    "volume": 1000.0 + i * 11.0,
                }
            )
    return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)


def _assert_no_lookahead(factor_name: str, required_cols: list[str]) -> None:
    panel = _make_panel()
    cutoff = pd.Timestamp("2025-03-12")

    factor = get_factor(factor_name)
    baseline = factor.compute(panel)

    future_mutated = panel.copy()
    mask = future_mutated["trade_date"] > cutoff
    for col in required_cols:
        if col == "adj_close":
            future_mutated.loc[mask, col] = future_mutated.loc[mask, col] * 7.0 + 123.0
        elif col == "volume":
            future_mutated.loc[mask, col] = future_mutated.loc[mask, col] * 9.0 + 777.0
        elif col in {"adj_high", "high"}:
            future_mutated.loc[mask, col] = future_mutated.loc[mask, col] * 6.0 + 66.0
        elif col in {"adj_low", "low"}:
            future_mutated.loc[mask, col] = future_mutated.loc[mask, col] * 4.0 + 44.0

    changed = factor.compute(future_mutated)
    pre_mask = panel["trade_date"] <= cutoff
    left = pd.to_numeric(baseline[pre_mask], errors="coerce").to_numpy()
    right = pd.to_numeric(changed[pre_mask], errors="coerce").to_numpy()
    np.testing.assert_allclose(left, right, rtol=0.0, atol=0.0, equal_nan=True)


def test_mvp_factors_no_lookahead():
    _assert_no_lookahead("ret_1", ["adj_close"])
    _assert_no_lookahead("ret_3", ["adj_close"])
    _assert_no_lookahead("ret_5", ["adj_close"])
    _assert_no_lookahead("ret_10", ["adj_close"])
    _assert_no_lookahead("ret_20", ["adj_close"])
    _assert_no_lookahead("ret_60", ["adj_close"])
    _assert_no_lookahead("ret_120", ["adj_close"])
    _assert_no_lookahead("volatility_5", ["adj_close"])
    _assert_no_lookahead("volatility_10", ["adj_close"])
    _assert_no_lookahead("volatility_20", ["adj_close"])
    _assert_no_lookahead("volatility_60", ["adj_close"])
    _assert_no_lookahead("volume_ratio_5_20", ["volume"])
    _assert_no_lookahead("volume_mean_5", ["volume"])
    _assert_no_lookahead("volume_mean_20", ["volume"])
    _assert_no_lookahead("volume_std_20", ["volume"])
    _assert_no_lookahead("volume_ratio_10_60", ["volume"])
    _assert_no_lookahead("price_position_20", ["adj_close"])
    _assert_no_lookahead("price_position_60", ["adj_close"])
    _assert_no_lookahead("price_position_120", ["adj_close"])
    _assert_no_lookahead("amplitude_5", ["adj_high", "adj_low", "adj_close"])
    _assert_no_lookahead("amplitude_20", ["adj_high", "adj_low", "adj_close"])
