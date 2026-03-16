from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import rolling_max_by_code, rolling_min_by_code, to_float_series


class _PricePositionFactor(BaseFactor):
    window: int = 0

    def __init__(self):
        super().__init__(
            name=f"price_position_{self.window}",
            dependencies=("adj_close",),
            lookback=self.window,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        adj_close = to_float_series(df["adj_close"])
        roll_min = rolling_min_by_code(adj_close, df["ts_code"], window=self.window)
        roll_max = rolling_max_by_code(adj_close, df["ts_code"], window=self.window)
        denominator = roll_max - roll_min
        out = (adj_close - roll_min) / denominator.replace(0.0, np.nan)
        return to_float_series(out)


@register_factor
class PricePosition20(_PricePositionFactor):
    window = 20


@register_factor
class PricePosition60(_PricePositionFactor):
    window = 60


@register_factor
class PricePosition120(_PricePositionFactor):
    window = 120
