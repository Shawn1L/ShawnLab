from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

from qfrf.factors.interface import load_factor_cross_section

KEY_COLUMNS = ["trade_date", "ts_code"]


def _iter_dates(start: str, end: str) -> Iterable[str]:
    left = pd.to_datetime(start, errors="coerce")
    right = pd.to_datetime(end, errors="coerce")
    if pd.isna(left) or pd.isna(right):
        raise ValueError(f"Invalid date range: start={start!r}, end={end!r}")
    if left > right:
        raise ValueError("start must be <= end.")
    for day in pd.date_range(left, right, freq="D"):
        yield day.strftime("%Y-%m-%d")


def _partition_exists(root: str | Path, trade_date: str) -> bool:
    path = Path(root) / f"date={trade_date}" / "part-00000.parquet"
    return path.exists()


def load_factor_label_panel(
    factors_dir: str,
    labels_dir: str,
    factor_name: str,
    label_name: str,
    start: str,
    end: str,
) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []
    daily_stats: list[dict[str, object]] = []

    for date_str in _iter_dates(start=start, end=end):
        factor_exists = _partition_exists(factors_dir, date_str)
        label_exists = _partition_exists(labels_dir, date_str)
        if not factor_exists or not label_exists:
            continue

        factor_df = load_factor_cross_section(
            trade_date=date_str,
            out_dir=factors_dir,
            columns=[factor_name],
        )
        label_df = load_factor_cross_section(
            trade_date=date_str,
            out_dir=labels_dir,
            columns=[label_name],
        )
        if factor_name not in factor_df.columns or label_name not in label_df.columns:
            continue

        merged = factor_df[KEY_COLUMNS + [factor_name]].merge(
            label_df[KEY_COLUMNS + [label_name]],
            on=KEY_COLUMNS,
            how="inner",
            validate="one_to_one",
        )
        merged = merged.rename(columns={factor_name: "factor", label_name: "label"})
        merged = merged.sort_values(KEY_COLUMNS).reset_index(drop=True)
        rows.append(merged)
        daily_stats.append(
            {
                "trade_date": date_str,
                "factor_rows": int(len(factor_df)),
                "label_rows": int(len(label_df)),
                "merged_rows": int(len(merged)),
            }
        )

    if not rows:
        out = pd.DataFrame(columns=["trade_date", "ts_code", "factor", "label"])
        out.attrs["daily_load_stats"] = []
        return out

    out = pd.concat(rows, ignore_index=True)
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out["ts_code"] = out["ts_code"].astype(str)
    out["factor"] = pd.to_numeric(out["factor"], errors="coerce")
    out["label"] = pd.to_numeric(out["label"], errors="coerce")
    out = out.dropna(subset=["trade_date", "ts_code"]).sort_values(KEY_COLUMNS).reset_index(drop=True)
    out.attrs["daily_load_stats"] = sorted(daily_stats, key=lambda x: str(x.get("trade_date", "")))
    return out
