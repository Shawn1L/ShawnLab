from __future__ import annotations

# Import factor modules so classes register themselves.
from qfrf.factors import amplitude as _amplitude  # noqa: F401
from qfrf.factors import liquidity as _liquidity  # noqa: F401
from qfrf.factors import momentum as _momentum  # noqa: F401
from qfrf.factors import price_position as _price_position  # noqa: F401
from qfrf.factors import volume as _volume  # noqa: F401
from qfrf.factors import volatility as _volatility  # noqa: F401
from qfrf.factors.interface import load_factor_cross_section, merge_factors_with_labels, prepare_research_dataset
from qfrf.factors.panel import load_factor_panel, summarize_panel_quality
from qfrf.factors.reporting import (
    collect_factor_nan_coverage_report,
    collect_range_reports,
    render_range_report_markdown,
    write_range_reports,
)
from qfrf.factors.registry import factor_specs, get_factor, get_factors, list_factors, max_lookback
from qfrf.factors.runner import build_factors_for_date, build_factors_for_range, get_required_history_start
from qfrf.factors.validators import build_validation_report, sample_manual_recalc_check

__all__ = [
    "build_factors_for_date",
    "build_factors_for_range",
    "build_validation_report",
    "collect_range_reports",
    "collect_factor_nan_coverage_report",
    "factor_specs",
    "get_required_history_start",
    "get_factor",
    "get_factors",
    "list_factors",
    "load_factor_cross_section",
    "load_factor_panel",
    "merge_factors_with_labels",
    "prepare_research_dataset",
    "max_lookback",
    "summarize_panel_quality",
    "render_range_report_markdown",
    "sample_manual_recalc_check",
    "write_range_reports",
]
