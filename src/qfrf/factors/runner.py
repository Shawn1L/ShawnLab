from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

from qfrf.data.api import get_calendar, get_universe
from qfrf.factors.panel import load_factor_panel
from qfrf.factors.registry import get_factors, max_lookback


def _as_calendar_index(calendar: Sequence[pd.Timestamp] | pd.DatetimeIndex) -> pd.DatetimeIndex:
    if isinstance(calendar, pd.DatetimeIndex):
        cal = calendar
    else:
        cal = pd.DatetimeIndex(pd.to_datetime(list(calendar), errors="coerce"))
    cal = cal.dropna().sort_values().normalize()
    if cal.empty:
        raise ValueError("Trading calendar is empty.")
    return cal


def _resolve_trade_date(
    trade_date: str,
    mode: str = "error",
    calendar: Sequence[pd.Timestamp] | pd.DatetimeIndex | None = None,
) -> pd.Timestamp:
    target = pd.to_datetime(trade_date, errors="coerce")
    if pd.isna(target):
        raise ValueError(f"Invalid trade_date: {trade_date!r}")
    target = pd.Timestamp(target).normalize()

    if mode == "assume_trading":
        return target

    src_calendar = calendar if calendar is not None else get_calendar(start="1990-01-01", end=trade_date)
    cal = _as_calendar_index(src_calendar)

    pos = int(cal.searchsorted(target, side="left"))
    if 0 <= pos < len(cal) and cal[pos] == target:
        return target

    if mode == "previous":
        prev_pos = int(cal.searchsorted(target, side="right")) - 1
        if prev_pos < 0:
            raise ValueError(f"Date before first trading day: {trade_date}")
        return pd.Timestamp(cal[prev_pos]).normalize()

    raise ValueError(f"Non-trading date: {trade_date}")


def _history_start_date(
    trade_date: pd.Timestamp,
    lookback: int,
    calendar: Sequence[pd.Timestamp] | pd.DatetimeIndex | None = None,
) -> str:
    src_calendar = calendar if calendar is not None else get_calendar(start="1990-01-01", end=trade_date.strftime("%Y-%m-%d"))
    cal = _as_calendar_index(src_calendar)
    target = pd.Timestamp(trade_date).normalize()
    pos = int(cal.searchsorted(target, side="left"))
    if not (0 <= pos < len(cal) and cal[pos] == target):
        raise ValueError(f"trade_date not in calendar: {pd.Timestamp(trade_date).strftime('%Y-%m-%d')}")
    start_pos = max(0, pos - int(lookback))
    return pd.Timestamp(cal[start_pos]).strftime("%Y-%m-%d")


def _partition_path(out_dir: str | Path, trade_date: str) -> Path:
    return Path(out_dir) / f"date={trade_date}" / "part-00000.parquet"


def _normalize_partition_keys(df: pd.DataFrame, *, name: str) -> pd.DataFrame:
    if "trade_date" not in df.columns or "ts_code" not in df.columns:
        raise ValueError(f"{name} missing key columns: trade_date, ts_code")
    out = df.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out["ts_code"] = out["ts_code"].astype(str)
    if out["trade_date"].isna().any() or out["ts_code"].isna().any():
        raise ValueError(f"{name} has invalid key values.")
    dup = int(out.duplicated(subset=["trade_date", "ts_code"]).sum())
    if dup > 0:
        raise ValueError(f"{name} has duplicated keys on (trade_date, ts_code): {dup}")
    return out


def _merge_existing_partition(existing_df: pd.DataFrame, new_df: pd.DataFrame) -> pd.DataFrame:
    old = _normalize_partition_keys(existing_df, name="existing_partition")
    new = _normalize_partition_keys(new_df, name="new_partition")

    old_idx = old.set_index(["trade_date", "ts_code"], drop=True)
    new_idx = new.set_index(["trade_date", "ts_code"], drop=True)

    old_keys = set(old_idx.index.tolist())
    new_keys = set(new_idx.index.tolist())
    if old_keys != new_keys:
        only_old = len(old_keys - new_keys)
        only_new = len(new_keys - old_keys)
        raise ValueError(
            "Key set mismatch between existing partition and new result: "
            f"only_in_existing={only_old}, only_in_new={only_new}"
        )
    if len(old_idx) != len(new_idx):
        raise ValueError(
            "Row count mismatch between existing partition and new result: "
            f"existing_rows={len(old_idx)}, new_rows={len(new_idx)}"
        )

    merged_idx = old_idx.copy()
    for col in new_idx.columns:
        merged_idx[col] = new_idx[col]
    merged = merged_idx.reset_index()

    merged = _normalize_partition_keys(merged, name="merged_partition")
    if len(merged) != len(old):
        raise ValueError(
            "Merged partition row count changed unexpectedly: "
            f"before={len(old)}, after={len(merged)}"
        )
    return merged.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)


def get_required_history_start(trade_date: str, factor_names: Sequence[str], mode: str = "previous") -> str:
    names = [str(n).strip() for n in factor_names if str(n).strip()]
    if not names:
        raise ValueError("No factors selected.")
    resolved_date = _resolve_trade_date(trade_date=trade_date, mode=mode)
    lookback = max_lookback(names)
    return _history_start_date(resolved_date, lookback)


def build_factors_for_date(
    trade_date: str,
    factor_names: Sequence[str],
    out_dir: str | Path,
    *,
    overwrite: bool = False,
    min_history: int | None = None,
    exclude_st: bool = True,
    require_trading: bool = True,
    mode: str = "error",
    merge_existing: bool = False,
    calendar: Sequence[pd.Timestamp] | pd.DatetimeIndex | None = None,
) -> pd.DataFrame:
    """
    Build one-day factor cross-section and write parquet partition.
    """
    names = [str(n).strip() for n in factor_names if str(n).strip()]
    if not names:
        raise ValueError("No factors selected.")

    resolved_ts = _resolve_trade_date(trade_date=trade_date, mode=mode, calendar=calendar)
    resolved_date = resolved_ts.strftime("%Y-%m-%d")
    output_path = _partition_path(out_dir=out_dir, trade_date=resolved_date)
    existing_partition: pd.DataFrame | None = None
    if output_path.exists() and merge_existing:
        existing_partition = pd.read_parquet(output_path)
        existing_partition = _normalize_partition_keys(existing_partition, name="existing_partition")
    if output_path.exists() and not overwrite and not merge_existing:
        return pd.read_parquet(output_path)

    lookback = max_lookback(names)
    required_min_history = 1
    effective_min_history = (
        required_min_history if min_history is None else max(int(min_history), required_min_history)
    )

    if existing_partition is not None:
        symbols = sorted(existing_partition["ts_code"].astype(str).unique().tolist())
    else:
        symbols = get_universe(
            date=resolved_date,
            min_history=int(effective_min_history),
            exclude_st=bool(exclude_st),
            require_trading=bool(require_trading),
            mode="assume_trading",
        )
    if not symbols:
        raise ValueError(f"Universe empty at {resolved_date}.")

    start_date = _history_start_date(resolved_ts, lookback, calendar=calendar)
    panel = load_factor_panel(symbols=symbols, start=start_date, end=resolved_date)
    if panel.empty:
        raise ValueError(f"Empty factor panel for {resolved_date}.")

    factors = get_factors(names)
    out = panel[["trade_date", "ts_code"]].copy()
    for factor in factors:
        out[factor.name] = factor.compute(panel)

    cross_section = out[out["trade_date"] == pd.Timestamp(resolved_date)].copy()
    cross_section = cross_section.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
    if cross_section.empty:
        raise ValueError(f"No factor rows generated for {resolved_date}.")
    cross_section = _normalize_partition_keys(cross_section, name="new_partition")

    final_output = cross_section
    if existing_partition is not None:
        final_output = _merge_existing_partition(existing_df=existing_partition, new_df=cross_section)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    final_output.to_parquet(output_path, index=False)
    return final_output


def build_factors_for_range(
    start: str,
    end: str,
    factor_names: Iterable[str],
    out_dir: str | Path,
    *,
    overwrite: bool = False,
    min_history: int | None = None,
    exclude_st: bool = True,
    require_trading: bool = True,
    merge_existing: bool = False,
) -> dict[str, int]:
    start_ts = pd.to_datetime(start, errors="coerce")
    end_ts = pd.to_datetime(end, errors="coerce")
    if pd.isna(start_ts) or pd.isna(end_ts):
        raise ValueError(f"Invalid date range: start={start!r}, end={end!r}")
    if start_ts > end_ts:
        raise ValueError("start must be <= end.")

    calendar = get_calendar(
        start=pd.Timestamp(start_ts).strftime("%Y-%m-%d"),
        end=pd.Timestamp(end_ts).strftime("%Y-%m-%d"),
    )

    built = 0
    skipped = 0
    for d in calendar:
        date_str = pd.Timestamp(d).strftime("%Y-%m-%d")
        p = _partition_path(out_dir=out_dir, trade_date=date_str)
        if p.exists() and not overwrite and not merge_existing:
            skipped += 1
            continue
        build_factors_for_date(
            trade_date=date_str,
            factor_names=list(factor_names),
            out_dir=out_dir,
            overwrite=overwrite,
            min_history=min_history,
            exclude_st=exclude_st,
            require_trading=require_trading,
            mode="error",
            merge_existing=merge_existing,
            calendar=calendar,
        )
        built += 1

    return {"built": built, "skipped": skipped, "total_dates": len(calendar)}
