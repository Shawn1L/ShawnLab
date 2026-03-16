from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.registry import get_factor, list_factors


def _sample_panel() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=180, freq="B")
    rows = []
    for ts_code, base in [("sh.600000", 10.0), ("sz.000001", 20.0)]:
        for i, d in enumerate(dates):
            close = base + i * 0.1
            rows.append(
                {
                    "trade_date": d,
                    "ts_code": ts_code,
                    "adj_close": close,
                    "adj_high": close * 1.02,
                    "adj_low": close * 0.98,
                    "volume": 1000.0 + i * 10.0,
                }
            )
    return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)


def test_registry_contains_mvp_factors():
    names = set(list_factors())
    expected = {
        "ret_1",
        "ret_3",
        "ret_5",
        "ret_10",
        "ret_20",
        "ret_60",
        "ret_120",
        "volatility_5",
        "volatility_10",
        "volatility_20",
        "volatility_60",
        "volume_ratio_5_20",
        "volume_mean_5",
        "volume_mean_20",
        "volume_std_20",
        "volume_ratio_10_60",
        "price_position_20",
        "price_position_60",
        "price_position_120",
        "amplitude_5",
        "amplitude_20",
    }
    assert expected.issubset(names)


def test_mvp_factor_compute_shape_and_finite_tail():
    panel = _sample_panel()
    for name in [
        "ret_1",
        "ret_3",
        "ret_5",
        "ret_10",
        "ret_20",
        "ret_60",
        "ret_120",
        "volatility_5",
        "volatility_10",
        "volatility_20",
        "volatility_60",
        "volume_ratio_5_20",
        "volume_mean_5",
        "volume_mean_20",
        "volume_std_20",
        "volume_ratio_10_60",
        "price_position_20",
        "price_position_60",
        "price_position_120",
        "amplitude_5",
        "amplitude_20",
    ]:
        factor = get_factor(name)
        series = factor.compute(panel)
        assert len(series) == len(panel)
        assert not np.isinf(pd.to_numeric(series, errors="coerce")).any()
        tail = series.groupby(panel["ts_code"]).tail(1)
        assert np.isfinite(pd.to_numeric(tail, errors="coerce")).all()
