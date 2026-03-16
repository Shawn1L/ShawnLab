from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import to_float_series


class _ReturnFactor(BaseFactor):
    window: int = 0

    def __init__(self):
        super().__init__(
            name=f"ret_{self.window}",
            dependencies=("adj_close",),
            lookback=self.window,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        adj_close = to_float_series(df["adj_close"])
        shifted = adj_close.groupby(df["ts_code"]).shift(self.window)
        out = adj_close / shifted.replace(0.0, np.nan) - 1.0
        return to_float_series(out)


@register_factor
class Ret1(_ReturnFactor):
    window = 1


@register_factor
class Ret3(_ReturnFactor):
    window = 3


@register_factor
class Ret10(_ReturnFactor):
    window = 10


@register_factor
class Ret5(_ReturnFactor):
    window = 5


@register_factor
class Ret20(_ReturnFactor):
    window = 20


@register_factor
class Ret60(_ReturnFactor):
    window = 60


@register_factor
class Ret120(_ReturnFactor):
    window = 120
