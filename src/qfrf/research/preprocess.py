from __future__ import annotations

import numpy as np
import pandas as pd


def _winsorize_mad(series: pd.Series, n_mad: float = 3.0) -> pd.Series:
    median = series.median()
    mad = (series - median).abs().median()
    if pd.isna(mad) or mad == 0:
        return series
    lower = median - n_mad * 1.4826 * mad
    upper = median + n_mad * 1.4826 * mad
    return series.clip(lower=lower, upper=upper)


def _winsorize_pct(series: pd.Series, lower_q: float = 0.01, upper_q: float = 0.99) -> pd.Series:
    lower = series.quantile(lower_q)
    upper = series.quantile(upper_q)
    return series.clip(lower=lower, upper=upper)


def _zscore(series: pd.Series) -> pd.Series:
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(np.zeros(len(series)), index=series.index, dtype=float)
    return (series - mean) / std


def prepare_factor_panel(
    df: pd.DataFrame,
    factor_nan_policy: str = "cross_section_median",
    label_nan_policy: str = "drop",
    winsorize_method: str | None = "mad",
    standardize: bool = True,
) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["trade_date", "ts_code", "factor", "label"])

    work = df.copy()
    work["trade_date"] = pd.to_datetime(work["trade_date"], errors="coerce")
    work["ts_code"] = work["ts_code"].astype(str)
    work["factor"] = pd.to_numeric(work["factor"], errors="coerce")
    work["label"] = pd.to_numeric(work["label"], errors="coerce")
    work = work.dropna(subset=["trade_date", "ts_code"])

    clean_label_policy = str(label_nan_policy).lower().strip()
    if clean_label_policy == "drop":
        work = work.dropna(subset=["label"])
    elif clean_label_policy != "keep":
        raise ValueError("label_nan_policy must be one of: keep, drop")

    clean_factor_policy = str(factor_nan_policy).lower().strip()
    if clean_factor_policy == "cross_section_median":
        grouped = work.groupby("trade_date", dropna=False)
        work["factor"] = grouped["factor"].transform(lambda s: s.fillna(s.median()))
        work = work.dropna(subset=["factor"])
    elif clean_factor_policy == "drop":
        work = work.dropna(subset=["factor"])
    elif clean_factor_policy != "keep":
        raise ValueError("factor_nan_policy must be one of: keep, drop, cross_section_median")

    clean_winsor = None if winsorize_method is None else str(winsorize_method).lower().strip()
    if clean_winsor in {"", "none"}:
        clean_winsor = None

    if clean_winsor == "mad":
        work["factor"] = work.groupby("trade_date", dropna=False)["factor"].transform(_winsorize_mad)
    elif clean_winsor == "winsor_pct":
        work["factor"] = work.groupby("trade_date", dropna=False)["factor"].transform(_winsorize_pct)
    elif clean_winsor is not None:
        raise ValueError("winsorize_method must be one of: None, mad, winsor_pct")

    if bool(standardize):
        work["factor"] = work.groupby("trade_date", dropna=False)["factor"].transform(_zscore)

    return work[["trade_date", "ts_code", "factor", "label"]].sort_values(["trade_date", "ts_code"]).reset_index(drop=True)

