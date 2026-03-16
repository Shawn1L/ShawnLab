from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import rolling_max_by_code, rolling_min_by_code, to_float_series


class _AmplitudeFactor(BaseFactor):
    window: int = 0

    def __init__(self):
        super().__init__(
            name=f"amplitude_{self.window}",
            dependencies=("adj_high", "adj_low", "adj_close"),
            lookback=self.window,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        # Preferred definition uses adjusted high/low; fallback to raw high/low if adjusted fields are unavailable.
        high_col = "adj_high" if "adj_high" in df.columns else "high"
        low_col = "adj_low" if "adj_low" in df.columns else "low"

        high_price = to_float_series(df[high_col])
        low_price = to_float_series(df[low_col])
        adj_close = to_float_series(df["adj_close"])

        roll_high = rolling_max_by_code(high_price, df["ts_code"], window=self.window)
        roll_low = rolling_min_by_code(low_price, df["ts_code"], window=self.window)
        out = (roll_high - roll_low) / adj_close.replace(0.0, np.nan)
        return to_float_series(out)


@register_factor
class Amplitude5(_AmplitudeFactor):
    window = 5


@register_factor
class Amplitude20(_AmplitudeFactor):
    window = 20
