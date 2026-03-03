from __future__ import annotations

from pathlib import Path
from typing import List

import pandas as pd

from qfrf.common.config import load_configs


def _processed_dir():
    cfg = load_configs()
    return Path(cfg.get("processed_dir", "data/processed"))


def _to_date_str(value) -> str:
    return pd.to_datetime(value).strftime("%Y-%m-%d")


def get_calendar(start, end) -> List[pd.Timestamp]:
    """
    Read processed calendar and return dates between [start, end].
    """
    calendar_path = _processed_dir() / "calendar.parquet"
    if not calendar_path.exists():
        return []
    df = pd.read_parquet(calendar_path)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end)
    mask = (df["date"] >= start_ts) & (df["date"] <= end_ts)
    return df.loc[mask, "date"].sort_values().tolist()


def get_universe(date, min_history=60, exclude_st=True, require_trading=True) -> List[str]:
    """
    Read prebuilt universe for one date from processed directory.
    The current build uses fixed MVP filters during build stage.
    """
    _ = (min_history, exclude_st, require_trading)
    date_str = _to_date_str(date)
    uni_path = _processed_dir() / "universe" / f"date={date_str}.parquet"
    if not uni_path.exists():
        return []
    df = pd.read_parquet(uni_path)
    if "symbol" not in df.columns:
        return []
    return sorted(df["symbol"].astype(str).dropna().unique().tolist())


def load_daily(symbols, start, end, fields=None) -> pd.DataFrame:
    """
    Load processed daily bars by date partitions and filter by symbols/fields.
    Returned dataframe is unique on (date, symbol) and sorted by date ascending.
    """
    start_ts = pd.to_datetime(start)
    end_ts = pd.to_datetime(end)
    daily_root = _processed_dir() / "daily_by_date"

    part_paths = []
    if not daily_root.exists():
        return pd.DataFrame(columns=["date", "symbol"])

    for part_dir in sorted(daily_root.glob("date=*")):
        if not part_dir.is_dir():
            continue
        date_str = part_dir.name.split("=", 1)[1]
        date_ts = pd.to_datetime(date_str, errors="coerce")
        if pd.isna(date_ts) or date_ts < start_ts or date_ts > end_ts:
            continue
        part_paths.extend(sorted(part_dir.glob("*.parquet")))

    if not part_paths:
        return pd.DataFrame(columns=["date", "symbol"])

    df = pd.concat([pd.read_parquet(path) for path in part_paths], ignore_index=True)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[(df["date"] >= start_ts) & (df["date"] <= end_ts)]

    if symbols:
        sym_set = {str(s) for s in symbols}
        df = df[df["symbol"].astype(str).isin(sym_set)]

    if fields:
        base_cols = ["date", "symbol"]
        final_cols = [c for c in base_cols + list(fields) if c in df.columns]
        df = df[final_cols]

    df = df.drop_duplicates(subset=["date", "symbol"], keep="last")
    df = df.sort_values(["date", "symbol"]).reset_index(drop=True)
    return df
