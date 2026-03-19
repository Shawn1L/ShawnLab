from __future__ import annotations

import pandas as pd


class TopKSelector:
    def __init__(self, k: int, *, ascending: bool = False):
        if int(k) <= 0:
            raise ValueError("k must be > 0")
        self.k = int(k)
        self.ascending = bool(ascending)

    def select(self, scores: pd.DataFrame) -> pd.DataFrame:
        required = {"ts_code", "score"}
        missing = sorted(required - set(scores.columns))
        if missing:
            raise ValueError(f"scores missing columns: {missing}")

        work = scores.copy()
        work["ts_code"] = work["ts_code"].astype(str)
        work["score"] = pd.to_numeric(work["score"], errors="coerce")
        work = work.dropna(subset=["ts_code", "score"])
        work = work.sort_values(["score", "ts_code"], ascending=[self.ascending, True]).head(self.k)
        work = work.reset_index(drop=True)
        if work.empty:
            work["weight"] = []
            return work
        weight = 1.0 / float(len(work))
        work["weight"] = weight
        return work
