from __future__ import annotations

import numpy as np
import pandas as pd


def to_float_series(values: pd.Series) -> pd.Series:
    out = pd.to_numeric(values, errors="coerce").astype(float)
    out = out.replace([np.inf, -np.inf], np.nan)
    return out


def rolling_mean_by_code(values: pd.Series, ts_code: pd.Series, window: int) -> pd.Series:
    grouped = to_float_series(values).groupby(ts_code)
    return grouped.rolling(window=window, min_periods=window).mean().reset_index(level=0, drop=True)


def rolling_std_by_code(values: pd.Series, ts_code: pd.Series, window: int) -> pd.Series:
    grouped = to_float_series(values).groupby(ts_code)
    return grouped.rolling(window=window, min_periods=window).std().reset_index(level=0, drop=True)


def rolling_min_by_code(values: pd.Series, ts_code: pd.Series, window: int) -> pd.Series:
    grouped = to_float_series(values).groupby(ts_code)
    return grouped.rolling(window=window, min_periods=window).min().reset_index(level=0, drop=True)


def rolling_max_by_code(values: pd.Series, ts_code: pd.Series, window: int) -> pd.Series:
    grouped = to_float_series(values).groupby(ts_code)
    return grouped.rolling(window=window, min_periods=window).max().reset_index(level=0, drop=True)
