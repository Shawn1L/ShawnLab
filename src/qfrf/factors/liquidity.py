from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import rolling_mean_by_code, to_float_series


@register_factor
class VolumeRatio5_20(BaseFactor):
    def __init__(self):
        super().__init__(
            name="volume_ratio_5_20",
            dependencies=("volume",),
            lookback=20,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        volume = to_float_series(df["volume"])
        ma5 = rolling_mean_by_code(volume, df["ts_code"], window=5)
        ma20 = rolling_mean_by_code(volume, df["ts_code"], window=20)
        ratio = ma5 / ma20.replace(0.0, np.nan)
        return to_float_series(ratio)
