from __future__ import annotations

import numpy as np
import pandas as pd


def summarize_coverage(load_stats: pd.DataFrame) -> dict[str, object]:
    if load_stats is None or load_stats.empty:
        return {
            "avg_daily_coverage": np.nan,
            "min_daily_coverage": np.nan,
            "coverage_days": 0,
        }

    work = load_stats.copy()
    work["factor_rows"] = pd.to_numeric(work["factor_rows"], errors="coerce")
    work["merged_rows"] = pd.to_numeric(work["merged_rows"], errors="coerce")
    base = work["factor_rows"].replace(0, np.nan)
    coverage = work["merged_rows"] / base
    return {
        "avg_daily_coverage": float(coverage.mean()) if coverage.notna().any() else np.nan,
        "min_daily_coverage": float(coverage.min()) if coverage.notna().any() else np.nan,
        "coverage_days": int(work["trade_date"].nunique()),
    }
