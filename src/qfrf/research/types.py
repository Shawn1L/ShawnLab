from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field

import pandas as pd


@dataclass
class FactorEvaluationResult:
    factor_name: str
    label_name: str
    summary: dict[str, object]
    daily_ic: pd.DataFrame
    rolling_ic: pd.DataFrame
    daily_quantile_returns: pd.DataFrame
    daily_spread: pd.DataFrame
    factor_distribution: pd.DataFrame
    daily_load_stats: pd.DataFrame = field(default_factory=pd.DataFrame)
