from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class BaseFactor:
    """Base class for all cross-sectional factors."""

    name: str = ""
    dependencies: tuple[str, ...] = ()
    lookback: int = 0

    def compute(self, df: pd.DataFrame) -> pd.Series:
        raise NotImplementedError("Factor must implement compute(df).")

