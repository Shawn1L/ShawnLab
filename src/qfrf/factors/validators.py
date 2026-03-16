from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

from qfrf.factors.registry import get_factor


def _factor_columns(df: pd.DataFrame, factor_columns: Iterable[str] | None = None) -> list[str]:
    if factor_columns is not None:
        return [str(c) for c in factor_columns if str(c) in df.columns]
    return [c for c in df.columns if c not in {"trade_date", "ts_code"}]


def null_ratio(df: pd.DataFrame, factor_columns: Iterable[str] | None = None) -> pd.Series:
    cols = _factor_columns(df, factor_columns)
    if not cols:
        return pd.Series(dtype=float)
    return df[cols].isna().mean().sort_index()


def inf_count(df: pd.DataFrame, factor_columns: Iterable[str] | None = None) -> pd.Series:
    cols = _factor_columns(df, factor_columns)
    if not cols:
        return pd.Series(dtype="int64")
    return pd.Series({c: int(np.isinf(pd.to_numeric(df[c], errors="coerce")).sum()) for c in cols})


def daily_security_count(df: pd.DataFrame) -> pd.Series:
    if "trade_date" not in df.columns or "ts_code" not in df.columns:
        return pd.Series(dtype="int64")
    return df.groupby("trade_date")["ts_code"].nunique().sort_index()


def distribution_stats(df: pd.DataFrame, factor_columns: Iterable[str] | None = None) -> pd.DataFrame:
    cols = _factor_columns(df, factor_columns)
    if not cols:
        return pd.DataFrame()

    rows: list[dict[str, float | str]] = []
    for col in cols:
        s = pd.to_numeric(df[col], errors="coerce")
        rows.append(
            {
                "factor": col,
                "mean": float(s.mean(skipna=True)),
                "median": float(s.median(skipna=True)),
                "p01": float(s.quantile(0.01)),
                "p05": float(s.quantile(0.05)),
                "p95": float(s.quantile(0.95)),
                "p99": float(s.quantile(0.99)),
            }
        )
    return pd.DataFrame(rows)


def build_validation_report(
    df: pd.DataFrame,
    factor_columns: Iterable[str] | None = None,
    *,
    min_daily_count: int | None = None,
    null_ratio_threshold: float = 0.6,
) -> dict[str, object]:
    cols = _factor_columns(df, factor_columns)
    nulls = null_ratio(df, cols)
    infs = inf_count(df, cols)
    daily_counts = daily_security_count(df)

    warnings: list[str] = []
    for name, ratio in nulls.items():
        if float(ratio) > float(null_ratio_threshold):
            warnings.append(f"{name}: null_ratio={ratio:.4f} > {null_ratio_threshold:.4f}")
    for name, cnt in infs.items():
        if int(cnt) > 0:
            warnings.append(f"{name}: inf_count={int(cnt)}")
    if min_daily_count is not None and not daily_counts.empty:
        bad_days = daily_counts[daily_counts < int(min_daily_count)]
        if not bad_days.empty:
            warnings.append(
                f"daily count below threshold on {len(bad_days)} date(s), min={int(bad_days.min())}, threshold={int(min_daily_count)}"
            )

    return {
        "factor_columns": cols,
        "null_ratio": {k: float(v) for k, v in nulls.to_dict().items()},
        "inf_count": {k: int(v) for k, v in infs.to_dict().items()},
        "daily_security_count": {str(k): int(v) for k, v in daily_counts.to_dict().items()},
        "distribution": distribution_stats(df, cols).to_dict(orient="records"),
        "warnings": warnings,
    }


def recompute_factors(
    panel_df: pd.DataFrame,
    factor_columns: Iterable[str],
) -> pd.DataFrame:
    """
    Recompute selected factors from panel input for manual verification.
    """
    required = {"trade_date", "ts_code"}
    missing = sorted(required - set(panel_df.columns))
    if missing:
        raise ValueError(f"panel_df missing required columns: {missing}")

    factor_names = [str(c) for c in factor_columns if str(c)]
    if not factor_names:
        raise ValueError("No factor names selected for recompute.")

    work = panel_df.copy()
    work["trade_date"] = pd.to_datetime(work["trade_date"], errors="coerce")
    work = work.dropna(subset=["trade_date", "ts_code"])
    work = work.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    for name in factor_names:
        factor = get_factor(name)
        missing_dep = [dep for dep in factor.dependencies if dep not in work.columns]
        if missing_dep:
            raise ValueError(f"panel_df missing dependencies for {name}: {missing_dep}")
        work[name] = factor.compute(work)
    return work


def sample_manual_recalc_check(
    panel_df: pd.DataFrame,
    factor_df: pd.DataFrame,
    factor_columns: Iterable[str] | None = None,
    *,
    trade_date: str | pd.Timestamp | None = None,
    sample_size: int = 5,
    tolerance: float = 1e-10,
    random_state: int = 42,
) -> dict[str, object]:
    """
    Compare stored factor values against formula recomputation for random sample symbols.
    """
    if sample_size <= 0:
        raise ValueError("sample_size must be > 0.")

    cols = _factor_columns(factor_df, factor_columns)
    if not cols:
        raise ValueError("No factor columns found for manual check.")
    expected = recompute_factors(panel_df, cols)

    factor_work = factor_df.copy()
    factor_work["trade_date"] = pd.to_datetime(factor_work["trade_date"], errors="coerce")
    factor_work = factor_work.dropna(subset=["trade_date", "ts_code"])

    target_date = pd.to_datetime(trade_date, errors="coerce") if trade_date is not None else factor_work["trade_date"].max()
    if pd.isna(target_date):
        raise ValueError("trade_date cannot be resolved for manual check.")

    left = factor_work[factor_work["trade_date"] == target_date][["trade_date", "ts_code"] + cols].copy()
    right = expected[expected["trade_date"] == target_date][["trade_date", "ts_code"] + cols].copy()
    joined = left.merge(right, on=["trade_date", "ts_code"], how="inner", suffixes=("_actual", "_recalc"))
    if joined.empty:
        raise ValueError(f"No overlapped rows for manual check at {pd.Timestamp(target_date).strftime('%Y-%m-%d')}.")

    rng = np.random.default_rng(int(random_state))
    unique_codes = joined["ts_code"].dropna().unique()
    picked = unique_codes[:sample_size] if len(unique_codes) <= sample_size else rng.choice(unique_codes, size=sample_size, replace=False)

    details: list[dict[str, object]] = []
    for code in picked:
        row = joined[joined["ts_code"] == code].iloc[0]
        item: dict[str, object] = {"trade_date": pd.Timestamp(target_date).strftime("%Y-%m-%d"), "ts_code": str(code)}
        passed = True
        for col in cols:
            actual = pd.to_numeric(pd.Series([row[f"{col}_actual"]]), errors="coerce").iloc[0]
            recalc = pd.to_numeric(pd.Series([row[f"{col}_recalc"]]), errors="coerce").iloc[0]
            if pd.isna(actual) and pd.isna(recalc):
                diff = 0.0
                ok = True
            else:
                diff = float(np.abs(actual - recalc))
                ok = bool(diff <= float(tolerance))
            item[f"{col}_abs_diff"] = diff
            item[f"{col}_ok"] = ok
            passed = passed and ok
        item["all_ok"] = passed
        details.append(item)

    fail_count = sum(1 for d in details if not bool(d["all_ok"]))
    return {
        "trade_date": pd.Timestamp(target_date).strftime("%Y-%m-%d"),
        "factor_columns": cols,
        "sample_size": len(details),
        "tolerance": float(tolerance),
        "failed_samples": int(fail_count),
        "all_passed": fail_count == 0,
        "details": details,
    }
