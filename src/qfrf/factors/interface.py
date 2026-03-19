from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

KEY_COLUMNS = ["trade_date", "ts_code"]


def _normalize_keys(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    if "trade_date" not in work.columns or "ts_code" not in work.columns:
        raise ValueError("DataFrame must include `trade_date` and `ts_code`.")
    work["trade_date"] = pd.to_datetime(work["trade_date"], errors="coerce")
    work["ts_code"] = work["ts_code"].astype(str)
    work = work.dropna(subset=KEY_COLUMNS)
    return work


def _ensure_unique_keys(df: pd.DataFrame, name: str) -> None:
    dup = int(df.duplicated(subset=KEY_COLUMNS).sum())
    if dup > 0:
        raise ValueError(f"{name} has duplicated keys on (trade_date, ts_code): {dup}")


def factor_partition_path(out_dir: str | Path, trade_date: str) -> Path:
    date_str = pd.to_datetime(trade_date, errors="coerce")
    if pd.isna(date_str):
        raise ValueError(f"Invalid trade_date: {trade_date!r}")
    return Path(out_dir) / f"date={pd.Timestamp(date_str).strftime('%Y-%m-%d')}" / "part-00000.parquet"


def load_factor_cross_section(
    trade_date: str,
    out_dir: str | Path,
    columns: Sequence[str] | None = None,
) -> pd.DataFrame:
    path = factor_partition_path(out_dir=out_dir, trade_date=trade_date)
    if not path.exists():
        raise FileNotFoundError(f"Factor partition not found: {path}")

    df = pd.read_parquet(path)
    df = _normalize_keys(df)
    _ensure_unique_keys(df, "factor_df")

    if columns is None:
        return df.sort_values(KEY_COLUMNS).reset_index(drop=True)
    selected = [c for c in columns if c in df.columns]
    return df[KEY_COLUMNS + selected].sort_values(KEY_COLUMNS).reset_index(drop=True)


def merge_factors_with_labels(
    factor_df: pd.DataFrame,
    label_df: pd.DataFrame,
    *,
    label_columns: Iterable[str] | None = None,
    how: str = "inner",
) -> pd.DataFrame:
    factors = _normalize_keys(factor_df)
    labels = _normalize_keys(label_df)
    _ensure_unique_keys(factors, "factor_df")
    _ensure_unique_keys(labels, "label_df")

    if label_columns is None:
        selected_labels = [c for c in labels.columns if c not in KEY_COLUMNS]
    else:
        selected_labels = [str(c) for c in label_columns if str(c) in labels.columns and str(c) not in KEY_COLUMNS]
    right = labels[KEY_COLUMNS + selected_labels].copy()

    merged = factors.merge(right, on=KEY_COLUMNS, how=how, validate="one_to_one")
    return merged.sort_values(KEY_COLUMNS).reset_index(drop=True)


def prepare_research_dataset(
    factor_df: pd.DataFrame,
    label_df: pd.DataFrame,
    *,
    factor_columns: Iterable[str] | None = None,
    label_columns: Iterable[str] | None = None,
    how: str = "inner",
    factor_nan_policy: str = "cross_section_median",
    label_nan_policy: str = "drop",
) -> pd.DataFrame:
    merged = merge_factors_with_labels(
        factor_df=factor_df,
        label_df=label_df,
        label_columns=label_columns,
        how=how,
    )

    if factor_columns is None:
        selected_factors = [c for c in factor_df.columns if c not in KEY_COLUMNS]
    else:
        selected_factors = [str(c) for c in factor_columns if str(c) in merged.columns and str(c) not in KEY_COLUMNS]
    if label_columns is None:
        selected_labels = [c for c in label_df.columns if c not in KEY_COLUMNS]
    else:
        selected_labels = [str(c) for c in label_columns if str(c) in merged.columns and str(c) not in KEY_COLUMNS]

    work = merged.copy()
    for col in selected_factors + selected_labels:
        work[col] = pd.to_numeric(work[col], errors="coerce")

    label_nan_policy = str(label_nan_policy).lower().strip()
    if label_nan_policy == "drop":
        if selected_labels:
            work = work.dropna(subset=selected_labels)
    elif label_nan_policy != "keep":
        raise ValueError("label_nan_policy must be one of: keep, drop")

    factor_nan_policy = str(factor_nan_policy).lower().strip()
    if factor_nan_policy == "cross_section_median":
        if selected_factors:
            grouped = work.groupby("trade_date", dropna=False)
            for col in selected_factors:
                work[col] = grouped[col].transform(lambda s: s.fillna(s.median()))
            work = work.dropna(subset=selected_factors)
    elif factor_nan_policy == "drop":
        if selected_factors:
            work = work.dropna(subset=selected_factors)
    elif factor_nan_policy != "keep":
        raise ValueError("factor_nan_policy must be one of: keep, drop, cross_section_median")

    keep_cols = KEY_COLUMNS + [c for c in selected_factors if c in work.columns] + [c for c in selected_labels if c in work.columns]
    return work[keep_cols].sort_values(KEY_COLUMNS).reset_index(drop=True)
