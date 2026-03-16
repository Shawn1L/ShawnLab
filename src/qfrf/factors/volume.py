from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.factors.base import BaseFactor
from qfrf.factors.registry import register_factor
from qfrf.factors.utils import rolling_mean_by_code, rolling_std_by_code, to_float_series


@register_factor
class VolumeMean5(BaseFactor):
    def __init__(self):
        super().__init__(
            name="volume_mean_5",
            dependencies=("volume",),
            lookback=5,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        volume = to_float_series(df["volume"])
        out = rolling_mean_by_code(volume, df["ts_code"], window=5)
        return to_float_series(out)


@register_factor
class VolumeMean20(BaseFactor):
    def __init__(self):
        super().__init__(
            name="volume_mean_20",
            dependencies=("volume",),
            lookback=20,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        volume = to_float_series(df["volume"])
        out = rolling_mean_by_code(volume, df["ts_code"], window=20)
        return to_float_series(out)


@register_factor
class VolumeStd20(BaseFactor):
    def __init__(self):
        super().__init__(
            name="volume_std_20",
            dependencies=("volume",),
            lookback=20,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        volume = to_float_series(df["volume"])
        out = rolling_std_by_code(volume, df["ts_code"], window=20)
        return to_float_series(out)


@register_factor
class VolumeRatio10_60(BaseFactor):
    def __init__(self):
        super().__init__(
            name="volume_ratio_10_60",
            dependencies=("volume",),
            lookback=60,
        )

    def compute(self, df: pd.DataFrame) -> pd.Series:
        volume = to_float_series(df["volume"])
        ma10 = rolling_mean_by_code(volume, df["ts_code"], window=10)
        ma60 = rolling_mean_by_code(volume, df["ts_code"], window=60)
        out = ma10 / ma60.replace(0.0, np.nan)
        return to_float_series(out)
