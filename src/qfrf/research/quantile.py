from __future__ import annotations

import numpy as np
import pandas as pd


def _assign_one_day_quantiles(one_day: pd.DataFrame, n_quantiles: int) -> pd.DataFrame:
    work = one_day.copy()
    try:
        work["quantile"] = pd.qcut(
            work["factor"],
            q=n_quantiles,
            labels=False,
            duplicates="drop",
        )
        work["quantile"] = pd.to_numeric(work["quantile"], errors="coerce") + 1
    except ValueError:
        work["quantile"] = np.nan
    return work


def assign_quantiles(df: pd.DataFrame, n_quantiles: int = 10) -> pd.DataFrame:
    parts: list[pd.DataFrame] = []
    for _, one_day in df.groupby("trade_date", dropna=False):
        clean = one_day.dropna(subset=["factor", "label"]).copy()
        if len(clean) < max(2, int(n_quantiles)):
            clean["quantile"] = np.nan
        else:
            clean = _assign_one_day_quantiles(clean, n_quantiles=int(n_quantiles))
        parts.append(clean)

    if not parts:
        return pd.DataFrame(columns=["trade_date", "ts_code", "factor", "label", "quantile"])
    return pd.concat(parts, ignore_index=True)


def compute_daily_quantile_returns(
    df: pd.DataFrame,
    n_quantiles: int = 10,
    min_samples_per_day: int = 30,
) -> pd.DataFrame:
    quantiled = assign_quantiles(df=df, n_quantiles=n_quantiles)
    quantiled = quantiled.dropna(subset=["quantile"])
    if quantiled.empty:
        return pd.DataFrame(columns=["trade_date", "quantile", "avg_label", "n"])

    per_day_n = quantiled.groupby("trade_date")["ts_code"].count()
    valid_days = per_day_n[per_day_n >= int(min_samples_per_day)].index
    quantiled = quantiled[quantiled["trade_date"].isin(valid_days)].copy()
    if quantiled.empty:
        return pd.DataFrame(columns=["trade_date", "quantile", "avg_label", "n"])
    quantiled["quantile"] = pd.to_numeric(quantiled["quantile"], errors="coerce")

    out = (
        quantiled.groupby(["trade_date", "quantile"], as_index=False)
        .agg(avg_label=("label", "mean"), n=("ts_code", "count"))
        .sort_values(["trade_date", "quantile"])
        .reset_index(drop=True)
    )
    return out


def compute_daily_spread(
    daily_quantile_returns: pd.DataFrame,
    top_quantile: int,
    bottom_quantile: int = 1,
) -> pd.DataFrame:
    if daily_quantile_returns.empty:
        return pd.DataFrame(
            columns=[
                "trade_date",
                "spread_return",
                "spread_available",
                "spread_status",
                "quantile_count",
                "top_quantile",
                "bottom_quantile",
            ]
        )

    work = daily_quantile_returns.copy()
    work["quantile"] = pd.to_numeric(work["quantile"], errors="coerce")
    top_q = float(top_quantile)
    bottom_q = float(bottom_quantile)

    rows: list[dict[str, object]] = []
    for trade_date, one_day in work.groupby("trade_date", dropna=False):
        one_day = one_day.dropna(subset=["quantile", "avg_label"]).copy()
        quantile_map = {
            float(q): float(ret)
            for q, ret in zip(one_day["quantile"].tolist(), one_day["avg_label"].tolist())
        }
        quantile_count = int(len(set(quantile_map.keys())))
        has_top = top_q in quantile_map
        has_bottom = bottom_q in quantile_map

        spread_value = np.nan
        spread_available = False
        if has_top and has_bottom:
            spread_value = quantile_map[top_q] - quantile_map[bottom_q]
            spread_available = True
            status = "ok"
        elif has_top and not has_bottom:
            status = "missing_bottom_quantile"
        elif (not has_top) and has_bottom:
            status = "missing_top_quantile"
        else:
            status = "missing_top_bottom_quantile"

        rows.append(
            {
                "trade_date": trade_date,
                "spread_return": spread_value,
                "spread_available": spread_available,
                "spread_status": status,
                "quantile_count": quantile_count,
                "top_quantile": int(top_quantile),
                "bottom_quantile": int(bottom_quantile),
            }
        )

    return pd.DataFrame(rows).sort_values("trade_date").reset_index(drop=True)


def compute_factor_distribution(
    df: pd.DataFrame,
    n_quantiles: int = 10,
) -> pd.DataFrame:
    quantiled = assign_quantiles(df=df, n_quantiles=n_quantiles)
    if quantiled.empty:
        return pd.DataFrame(columns=["trade_date", "quantile", "n", "factor_mean", "factor_std"])

    out = (
        quantiled.dropna(subset=["quantile"])
        .groupby(["trade_date", "quantile"], as_index=False)
        .agg(
            n=("ts_code", "count"),
            factor_mean=("factor", "mean"),
            factor_std=("factor", "std"),
        )
        .sort_values(["trade_date", "quantile"])
        .reset_index(drop=True)
    )
    return out


def compute_monotonicity_score(daily_quantile_returns: pd.DataFrame) -> float:
    if daily_quantile_returns.empty:
        return np.nan
    mean_by_q = daily_quantile_returns.groupby("quantile")["avg_label"].mean().sort_index()
    if len(mean_by_q) < 2:
        return np.nan
    q_index = pd.Series(mean_by_q.index.astype(float), index=mean_by_q.index)
    return float(q_index.corr(mean_by_q, method="spearman"))


def summarize_quantile_returns(
    daily_quantile_returns: pd.DataFrame,
    daily_spread: pd.DataFrame,
) -> dict[str, object]:
    mean_by_q = (
        daily_quantile_returns.groupby("quantile")["avg_label"].mean().sort_index()
        if not daily_quantile_returns.empty
        else pd.Series(dtype=float)
    )
    spread = daily_spread["spread_return"].dropna() if not daily_spread.empty else pd.Series(dtype=float)
    spread_std = float(spread.std(ddof=1)) if len(spread) else np.nan
    spread_status_counts: dict[str, int] = {}
    spread_unavailable_days = 0
    if not daily_spread.empty and "spread_status" in daily_spread.columns:
        counts = daily_spread["spread_status"].value_counts(dropna=False)
        spread_status_counts = {str(k): int(v) for k, v in counts.items()}
    if not daily_spread.empty and "spread_available" in daily_spread.columns:
        spread_unavailable_days = int((~daily_spread["spread_available"].fillna(False)).sum())

    return {
        "quantile_mean_returns": {f"q{int(k)}": float(v) for k, v in mean_by_q.items()},
        "monotonicity_score": compute_monotonicity_score(daily_quantile_returns),
        "spread_mean": float(spread.mean()) if len(spread) else np.nan,
        "spread_std": spread_std,
        "spread_ir": float(spread.mean() / spread_std) if len(spread) and spread_std > 0 else np.nan,
        "spread_positive_ratio": float((spread > 0).mean()) if len(spread) else np.nan,
        "spread_valid_days": int(spread.notna().sum()) if len(spread) else 0,
        "spread_unavailable_days": spread_unavailable_days,
        "spread_status_counts": spread_status_counts,
    }
