from __future__ import annotations

import pandas as pd

from qfrf.research.ic import compute_daily_ic, compute_rolling_ic, summarize_ic
from qfrf.research.loaders import load_factor_label_panel
from qfrf.research.metrics import summarize_coverage
from qfrf.research.preprocess import prepare_factor_panel
from qfrf.research.quantile import (
    compute_daily_quantile_returns,
    compute_daily_spread,
    compute_factor_distribution,
    summarize_quantile_returns,
)
from qfrf.research.types import FactorEvaluationResult


def evaluate_factor(
    factors_dir: str,
    labels_dir: str,
    factor_name: str,
    label_name: str,
    start: str,
    end: str,
    n_quantiles: int = 10,
    factor_nan_policy: str = "cross_section_median",
    label_nan_policy: str = "drop",
    winsorize_method: str | None = "mad",
    standardize: bool = True,
    min_samples_per_day: int = 30,
) -> FactorEvaluationResult:
    panel = load_factor_label_panel(
        factors_dir=factors_dir,
        labels_dir=labels_dir,
        factor_name=factor_name,
        label_name=label_name,
        start=start,
        end=end,
    )
    load_stats_raw = panel.attrs.get("daily_load_stats", [])
    load_stats = pd.DataFrame(load_stats_raw) if isinstance(load_stats_raw, list) else pd.DataFrame()

    clean = prepare_factor_panel(
        panel,
        factor_nan_policy=factor_nan_policy,
        label_nan_policy=label_nan_policy,
        winsorize_method=winsorize_method,
        standardize=standardize,
    )

    daily_ic = compute_daily_ic(clean, min_samples_per_day=min_samples_per_day)
    rolling_ic = compute_rolling_ic(daily_ic, window=20)
    ic_summary = summarize_ic(daily_ic)

    daily_quantile_returns = compute_daily_quantile_returns(
        clean,
        n_quantiles=n_quantiles,
        min_samples_per_day=min_samples_per_day,
    )
    daily_spread = compute_daily_spread(
        daily_quantile_returns=daily_quantile_returns,
        top_quantile=n_quantiles,
        bottom_quantile=1,
    )
    factor_distribution = compute_factor_distribution(clean, n_quantiles=n_quantiles)
    quantile_summary = summarize_quantile_returns(daily_quantile_returns, daily_spread)
    coverage_summary = summarize_coverage(load_stats)

    summary: dict[str, object] = {
        "factor_name": factor_name,
        "label_name": label_name,
        "start": start,
        "end": end,
        "n_quantiles": int(n_quantiles),
        "min_samples_per_day": int(min_samples_per_day),
        "factor_nan_policy": str(factor_nan_policy),
        "label_nan_policy": str(label_nan_policy),
        "winsorize_method": (None if winsorize_method is None else str(winsorize_method)),
        "standardize": bool(standardize),
    }
    summary.update(ic_summary)
    # Keep explicit alias for downstream readability.
    summary["ic_valid_days"] = summary.get("valid_days")
    summary.update(quantile_summary)
    summary.update(coverage_summary)

    return FactorEvaluationResult(
        factor_name=factor_name,
        label_name=label_name,
        summary=summary,
        daily_ic=daily_ic,
        rolling_ic=rolling_ic,
        daily_quantile_returns=daily_quantile_returns,
        daily_spread=daily_spread,
        factor_distribution=factor_distribution,
        daily_load_stats=load_stats,
    )
