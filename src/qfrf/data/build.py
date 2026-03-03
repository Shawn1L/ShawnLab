from __future__ import annotations

import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

import pandas as pd

from qfrf.common.logging import init_logger
from qfrf.data.schema import normalize_df


@dataclass
class _ReadResult:
    df: pd.DataFrame
    input_rows: int
    dropped_bad_rows: int
    min_date: Optional[pd.Timestamp]
    max_date: Optional[pd.Timestamp]
    symbols: set[str]


def _ensure_clean_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _iter_batches(items: Sequence[Path], batch_size: int) -> Iterable[List[Path]]:
    for i in range(0, len(items), batch_size):
        yield list(items[i : i + batch_size])


def _read_and_normalize_one(file_path: Path, start: pd.Timestamp | None, end: pd.Timestamp | None) -> _ReadResult:
    raw = pd.read_csv(file_path)
    input_rows = len(raw)
    df = normalize_df(raw)

    if "date" not in df.columns or "symbol" not in df.columns:
        return _ReadResult(
            df=pd.DataFrame(),
            input_rows=input_rows,
            dropped_bad_rows=input_rows,
            min_date=None,
            max_date=None,
            symbols=set(),
        )

    symbol_clean = df["symbol"].astype(str).str.strip()
    bad_mask = df["date"].isna() | symbol_clean.eq("") | symbol_clean.eq("nan")
    dropped_bad_rows = int(bad_mask.sum())
    df = df.loc[~bad_mask].copy()
    df["symbol"] = symbol_clean.loc[~bad_mask]

    if start is not None:
        df = df[df["date"] >= start]
    if end is not None:
        df = df[df["date"] <= end]

    if df.empty:
        return _ReadResult(
            df=df,
            input_rows=input_rows,
            dropped_bad_rows=dropped_bad_rows,
            min_date=None,
            max_date=None,
            symbols=set(),
        )

    return _ReadResult(
        df=df,
        input_rows=input_rows,
        dropped_bad_rows=dropped_bad_rows,
        min_date=df["date"].min(),
        max_date=df["date"].max(),
        symbols=set(df["symbol"].unique().tolist()),
    )


def _choose_benchmark_calendar_file(benchmarks_dir: Path) -> Optional[Path]:
    files = sorted(benchmarks_dir.glob("*.csv"))
    if not files:
        return None

    for file_path in files:
        if "000300" in file_path.name:
            return file_path

    for file_path in files:
        if "000001" in file_path.name:
            return file_path

    return files[0]


def build_processed_data(
    raw_daily_dir,
    benchmarks_dir,
    out_dir,
    workers=4,
    start=None,
    end=None,
    min_history: int = 60,
    exclude_st: bool = True,
    require_trading: bool = True,
) -> Dict[str, object]:
    """
    Build processed data artifacts from raw daily CSV files.

    Outputs:
    - {out_dir}/daily_by_date/date=YYYY-MM-DD/part-xxxxx.parquet
    - {out_dir}/calendar.parquet
    - {out_dir}/universe/date=YYYY-MM-DD.parquet
    """
    logger = init_logger("qfrf.data.build")
    t0 = time.time()

    raw_daily_dir = Path(raw_daily_dir)
    benchmarks_dir = Path(benchmarks_dir)
    out_dir = Path(out_dir)

    start_ts = pd.to_datetime(start) if start else None
    end_ts = pd.to_datetime(end) if end else None

    daily_out_dir = out_dir / "daily_by_date"
    universe_out_dir = out_dir / "universe"
    calendar_out_file = out_dir / "calendar.parquet"
    reconcile_out_file = out_dir / "reconcile.json"

    out_dir.mkdir(parents=True, exist_ok=True)
    _ensure_clean_dir(daily_out_dir)
    _ensure_clean_dir(universe_out_dir)
    if calendar_out_file.exists():
        calendar_out_file.unlink()
    if reconcile_out_file.exists():
        reconcile_out_file.unlink()

    csv_files = sorted(raw_daily_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found: {raw_daily_dir}")

    stats: Dict[str, object] = {
        "input_files": len(csv_files),
        "input_rows": 0,
        "output_rows": 0,
        "dropped_bad_rows": 0,
        "duplicated_rows": 0,
        "min_date": None,
        "max_date": None,
        "unique_symbols": 0,
        "elapsed_seconds": None,
    }

    symbols_all: set[str] = set()
    part_id = 0
    batch_size = max(20, workers * 50)

    logger.info("Scan complete: %s csv files, batch_size=%s", len(csv_files), batch_size)

    for batch_files in _iter_batches(csv_files, batch_size=batch_size):
        if workers and workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                results = list(executor.map(lambda p: _read_and_normalize_one(p, start_ts, end_ts), batch_files))
        else:
            results = [_read_and_normalize_one(path, start_ts, end_ts) for path in batch_files]

        batch_frames: list[pd.DataFrame] = []
        for result in results:
            stats["input_rows"] = int(stats["input_rows"]) + result.input_rows
            stats["dropped_bad_rows"] = int(stats["dropped_bad_rows"]) + result.dropped_bad_rows
            symbols_all.update(result.symbols)

            if result.min_date is not None:
                stats["min_date"] = result.min_date if stats["min_date"] is None else min(stats["min_date"], result.min_date)
            if result.max_date is not None:
                stats["max_date"] = result.max_date if stats["max_date"] is None else max(stats["max_date"], result.max_date)

            if not result.df.empty:
                batch_frames.append(result.df)

        if not batch_frames:
            continue

        batch_df = pd.concat(batch_frames, ignore_index=True)
        batch_df["date_str"] = batch_df["date"].dt.strftime("%Y-%m-%d")
        for date_str, df_date in batch_df.groupby("date_str", sort=False):
            part_dir = daily_out_dir / f"date={date_str}"
            part_dir.mkdir(parents=True, exist_ok=True)
            part_file = part_dir / f"part-{part_id:05d}.parquet"
            df_date = df_date.drop(columns=["date_str"])
            df_date.to_parquet(part_file, index=False)
            part_id += 1

    logger.info("Initial write complete, start per-date dedup and universe generation")

    history_count: Dict[str, int] = {}
    stock_dates: set[pd.Timestamp] = set()

    for part_dir in sorted(daily_out_dir.glob("date=*")):
        parquet_files = sorted(part_dir.glob("*.parquet"))
        if not parquet_files:
            continue

        df_date = pd.concat([pd.read_parquet(path) for path in parquet_files], ignore_index=True)
        before = len(df_date)
        df_date = df_date.drop_duplicates(subset=["date", "symbol"], keep="last")
        after = len(df_date)
        stats["duplicated_rows"] = int(stats["duplicated_rows"]) + (before - after)
        stats["output_rows"] = int(stats["output_rows"]) + after

        df_date = df_date.sort_values(["date", "symbol"]).reset_index(drop=True)

        for path in parquet_files:
            path.unlink()
        dedup_file = part_dir / "part-00000.parquet"
        df_date.to_parquet(dedup_file, index=False)

        trade_date = pd.to_datetime(part_dir.name.split("=", 1)[1])
        stock_dates.add(trade_date)

        prev_counts = df_date["symbol"].map(history_count).fillna(0).astype("int64")
        curr_counts = prev_counts + 1
        for sym, cnt in zip(df_date["symbol"], curr_counts):
            history_count[str(sym)] = int(cnt)

        mask = curr_counts >= min_history
        if require_trading and "trade_status" in df_date.columns:
            mask &= df_date["trade_status"] == 1
        if exclude_st and "is_st" in df_date.columns:
            mask &= df_date["is_st"] == 0
        if "volume" in df_date.columns:
            mask &= df_date["volume"] > 0
        if "close" in df_date.columns:
            mask &= df_date["close"] > 0

        uni_df = df_date.loc[mask, ["date", "symbol"]].copy()
        uni_file = universe_out_dir / f"date={trade_date:%Y-%m-%d}.parquet"
        uni_df.to_parquet(uni_file, index=False)

    benchmark_file = _choose_benchmark_calendar_file(benchmarks_dir)
    if benchmark_file is None:
        raise FileNotFoundError(f"No benchmark CSV files found: {benchmarks_dir}")

    bench_df = pd.read_csv(benchmark_file, usecols=["date"])
    bench_dates = set(pd.to_datetime(bench_df["date"], errors="coerce").dropna().tolist())
    common_calendar = sorted(stock_dates.intersection(bench_dates))
    pd.DataFrame({"date": common_calendar}).to_parquet(calendar_out_file, index=False)

    stats["unique_symbols"] = len(symbols_all)
    if isinstance(stats["min_date"], pd.Timestamp):
        stats["min_date"] = stats["min_date"].strftime("%Y-%m-%d")
    if isinstance(stats["max_date"], pd.Timestamp):
        stats["max_date"] = stats["max_date"].strftime("%Y-%m-%d")
    stats["elapsed_seconds"] = round(time.time() - t0, 3)

    reconcile = {
        "build_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "config_snapshot": {
            "raw_daily_dir": str(raw_daily_dir),
            "benchmarks_dir": str(benchmarks_dir),
            "out_dir": str(out_dir),
            "workers": int(workers),
            "start": start,
            "end": end,
            "min_history": int(min_history),
            "exclude_st": bool(exclude_st),
            "require_trading": bool(require_trading),
        },
        "stats": stats,
    }
    reconcile_out_file.write_text(json.dumps(reconcile, ensure_ascii=False, indent=2), encoding="utf-8")

    logger.info("Build completed: %s", stats)
    return stats

