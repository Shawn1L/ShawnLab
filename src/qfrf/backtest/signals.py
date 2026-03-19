from __future__ import annotations

import pandas as pd


def build_equal_weight_signal(selected: pd.DataFrame) -> dict[str, float]:
    if selected.empty:
        return {}
    work = selected.copy()
    work["ts_code"] = work["ts_code"].astype(str)
    if "weight" not in work.columns:
        w = 1.0 / float(len(work))
        work["weight"] = w
    work["weight"] = pd.to_numeric(work["weight"], errors="coerce").fillna(0.0)
    grouped = work.groupby("ts_code", as_index=False)["weight"].sum()
    total = float(grouped["weight"].sum())
    if total <= 0:
        return {}
    grouped["weight"] = grouped["weight"] / total
    return dict(zip(grouped["ts_code"], grouped["weight"]))
