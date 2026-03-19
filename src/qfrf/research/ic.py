from __future__ import annotations

import numpy as np
import pandas as pd


def _safe_corr(x: pd.Series, y: pd.Series, method: str) -> float:
    if len(x) < 2 or x.nunique() < 2 or y.nunique() < 2:
        return np.nan
    return float(x.corr(y, method=method))


def compute_daily_ic(df: pd.DataFrame, min_samples_per_day: int = 30) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for trade_date, one_day in df.groupby("trade_date", dropna=False):
        clean = one_day[["factor", "label"]].dropna()
        n = int(len(clean))
        row: dict[str, object] = {
            "trade_date": trade_date,
            "n": n,
            "ic": np.nan,
            "rank_ic": np.nan,
            "factor_mean": np.nan,
            "factor_std": np.nan,
            "label_mean": np.nan,
            "label_std": np.nan,
        }
        if n >= int(min_samples_per_day):
            row["ic"] = _safe_corr(clean["factor"], clean["label"], method="pearson")
            row["rank_ic"] = _safe_corr(clean["factor"], clean["label"], method="spearman")
            row["factor_mean"] = float(clean["factor"].mean())
            row["factor_std"] = float(clean["factor"].std(ddof=0))
            row["label_mean"] = float(clean["label"].mean())
            row["label_std"] = float(clean["label"].std(ddof=0))
        rows.append(row)

    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(
            columns=["trade_date", "n", "ic", "rank_ic", "factor_mean", "factor_std", "label_mean", "label_std"]
        )
    return out.sort_values("trade_date").reset_index(drop=True)


def _series_summary(values: pd.Series, prefix: str) -> dict[str, float]:
    clean = values.dropna()
    if clean.empty:
        return {
            f"mean_{prefix}": np.nan,
            f"std_{prefix}": np.nan,
            f"{prefix}_ir": np.nan,
            f"positive_{prefix}_ratio": np.nan,
            f"{prefix}_t_stat": np.nan,
        }
    std = float(clean.std(ddof=1))
    t_stat = float(clean.mean() / (std / np.sqrt(len(clean)))) if std > 0 else np.nan
    return {
        f"mean_{prefix}": float(clean.mean()),
        f"std_{prefix}": std,
        f"{prefix}_ir": float(clean.mean() / std) if std > 0 else np.nan,
        f"positive_{prefix}_ratio": float((clean > 0).mean()),
        f"{prefix}_t_stat": t_stat,
    }


def summarize_ic(daily_ic: pd.DataFrame) -> dict[str, object]:
    out: dict[str, object] = {
        "n_days": int(len(daily_ic)),
        "valid_days": int(daily_ic["ic"].notna().sum()) if "ic" in daily_ic.columns else 0,
    }
    out.update(_series_summary(daily_ic["ic"] if "ic" in daily_ic.columns else pd.Series(dtype=float), "ic"))
    out.update(
        _series_summary(
            daily_ic["rank_ic"] if "rank_ic" in daily_ic.columns else pd.Series(dtype=float),
            "rank_ic",
        )
    )
    return out


def compute_rolling_ic(daily_ic: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    if daily_ic.empty:
        return pd.DataFrame(
            columns=[
                "trade_date",
                "ic",
                "rank_ic",
                "rolling_mean_ic",
                "rolling_mean_rank_ic",
                "rolling_std_ic",
                "rolling_ic_ir",
            ]
        )

    out = daily_ic[["trade_date", "ic", "rank_ic"]].copy()
    out = out.sort_values("trade_date").reset_index(drop=True)
    out["rolling_mean_ic"] = out["ic"].rolling(window=window, min_periods=window).mean()
    out["rolling_mean_rank_ic"] = out["rank_ic"].rolling(window=window, min_periods=window).mean()
    out["rolling_std_ic"] = out["ic"].rolling(window=window, min_periods=window).std(ddof=1)
    out["rolling_ic_ir"] = out["rolling_mean_ic"] / out["rolling_std_ic"]
    return out

