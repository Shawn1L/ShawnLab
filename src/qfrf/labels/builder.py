from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

from qfrf.data.api import get_calendar, get_universe
from qfrf.factors.panel import load_factor_panel


def _resolve_trade_date(trade_date: str, mode: str = "error") -> pd.Timestamp:
    target = pd.to_datetime(trade_date, errors="coerce")
    if pd.isna(target):
        raise ValueError(f"Invalid trade_date: {trade_date!r}")
    target = pd.Timestamp(target).normalize()

    calendar = get_calendar(start="1990-01-01", end=target.strftime("%Y-%m-%d"))
    if not calendar:
        raise ValueError("Trading calendar is empty.")
    cal = pd.to_datetime(pd.Series(calendar), errors="coerce").dropna().sort_values().reset_index(drop=True)
    if cal.empty:
        raise ValueError("Trading calendar has no valid date.")

    if target in set(cal):
        return target
    if mode == "previous":
        prev = cal[cal <= target]
        if prev.empty:
            raise ValueError(f"Date before first trading day: {trade_date}")
        return pd.Timestamp(prev.max()).normalize()
    raise ValueError(f"Non-trading date: {trade_date}")


def _max_available_date() -> pd.Timestamp:
    calendar = get_calendar(start="1990-01-01", end="2099-12-31")
    if not calendar:
        raise ValueError("Trading calendar is empty.")
    return pd.Timestamp(pd.to_datetime(pd.Series(calendar), errors="coerce").dropna().max()).normalize()


def _future_window_end(trade_date: pd.Timestamp, max_horizon: int) -> pd.Timestamp:
    calendar = get_calendar(start=trade_date.strftime("%Y-%m-%d"), end="2099-12-31")
    cal = pd.to_datetime(pd.Series(calendar), errors="coerce").dropna().sort_values().reset_index(drop=True)
    if cal.empty:
        raise ValueError("Trading calendar is empty.")
    idx = int(cal[cal == trade_date].index.max()) if (cal == trade_date).any() else 0
    end_idx = min(len(cal) - 1, idx + int(max_horizon))
    return pd.Timestamp(cal.iloc[end_idx]).normalize()


def compute_forward_labels(panel_df: pd.DataFrame, horizons: Sequence[int]) -> pd.DataFrame:
    required = {"trade_date", "ts_code", "adj_close"}
    missing = sorted(required - set(panel_df.columns))
    if missing:
        raise ValueError(f"panel_df missing required columns: {missing}")

    work = panel_df.copy()
    work["trade_date"] = pd.to_datetime(work["trade_date"], errors="coerce")
    work["ts_code"] = work["ts_code"].astype(str)
    work["adj_close"] = pd.to_numeric(work["adj_close"], errors="coerce")
    work = work.dropna(subset=["trade_date", "ts_code"]).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    out = work[["trade_date", "ts_code"]].copy()
    grouped = work["adj_close"].groupby(work["ts_code"])
    for h in sorted({int(x) for x in horizons if int(x) > 0}):
        future = grouped.shift(-h)
        out[f"label_fwd_{h}"] = future / work["adj_close"] - 1.0
    return out


def _partition_path(out_dir: str | Path, trade_date: str) -> Path:
    return Path(out_dir) / f"date={trade_date}" / "part-00000.parquet"


def build_labels_for_date(
    trade_date: str,
    out_dir: str | Path,
    *,
    horizons: Sequence[int] = (5, 10),
    overwrite: bool = False,
    min_history: int | None = None,
    exclude_st: bool = True,
    require_trading: bool = True,
    mode: str = "error",
) -> pd.DataFrame:
    horizons = sorted({int(h) for h in horizons if int(h) > 0})
    if not horizons:
        raise ValueError("No valid horizons selected.")

    resolved = _resolve_trade_date(trade_date=trade_date, mode=mode).strftime("%Y-%m-%d")
    output_path = _partition_path(out_dir=out_dir, trade_date=resolved)
    if output_path.exists() and not overwrite:
        return pd.read_parquet(output_path)

    required_min_history = 1
    effective_min_history = (
        required_min_history if min_history is None else max(int(min_history), required_min_history)
    )

    symbols = get_universe(
        date=resolved,
        min_history=int(effective_min_history),
        exclude_st=bool(exclude_st),
        require_trading=bool(require_trading),
        mode="error",
    )
    if not symbols:
        raise ValueError(f"Universe empty at {resolved}.")

    resolved_ts = pd.Timestamp(resolved)
    panel_end = _future_window_end(resolved_ts, max_horizon=max(horizons))
    panel = load_factor_panel(
        symbols=symbols,
        start=resolved,
        end=panel_end.strftime("%Y-%m-%d"),
        fields=["adj_close"],
    )
    if panel.empty:
        raise ValueError(f"Empty panel for {resolved}.")

    labels = compute_forward_labels(panel_df=panel, horizons=horizons)
    cross = labels[labels["trade_date"] == resolved_ts].copy()
    cross = cross.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cross.to_parquet(output_path, index=False)
    return cross


def build_labels_for_range(
    start: str,
    end: str,
    out_dir: str | Path,
    *,
    horizons: Sequence[int] = (5, 10),
    overwrite: bool = False,
    min_history: int | None = None,
    exclude_st: bool = True,
    require_trading: bool = True,
) -> dict[str, int]:
    start_ts = pd.to_datetime(start, errors="coerce")
    end_ts = pd.to_datetime(end, errors="coerce")
    if pd.isna(start_ts) or pd.isna(end_ts):
        raise ValueError(f"Invalid date range: start={start!r}, end={end!r}")
    if start_ts > end_ts:
        raise ValueError("start must be <= end.")

    max_date = _max_available_date()
    safe_end = min(pd.Timestamp(end_ts).normalize(), max_date)
    calendar = get_calendar(
        start=pd.Timestamp(start_ts).strftime("%Y-%m-%d"),
        end=safe_end.strftime("%Y-%m-%d"),
    )

    built = 0
    skipped = 0
    for d in calendar:
        date_str = pd.Timestamp(d).strftime("%Y-%m-%d")
        p = _partition_path(out_dir=out_dir, trade_date=date_str)
        if p.exists() and not overwrite:
            skipped += 1
            continue
        build_labels_for_date(
            trade_date=date_str,
            out_dir=out_dir,
            horizons=horizons,
            overwrite=overwrite,
            min_history=min_history,
            exclude_st=exclude_st,
            require_trading=require_trading,
            mode="error",
        )
        built += 1

    return {"built": built, "skipped": skipped, "total_dates": len(calendar)}
