from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import rolling_std_by_code, to_float_series


class _VolatilityFactor(BaseFactor):
    window: int = 0

    def __init__(self):
        super().__init__(
            name=f"volatility_{self.window}",
            dependencies=("adj_close",),
            lookback=self.window,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        adj_close = to_float_series(df["adj_close"])
        log_ret = np.log(adj_close / adj_close.groupby(df["ts_code"]).shift(1))
        vol = rolling_std_by_code(log_ret, df["ts_code"], window=self.window)
        return to_float_series(vol)


@register_factor
class Volatility5(_VolatilityFactor):
    window = 5


@register_factor
class Volatility10(_VolatilityFactor):
    window = 10


@register_factor
class Volatility20(_VolatilityFactor):
    window = 20


@register_factor
class Volatility60(_VolatilityFactor):
    window = 60
