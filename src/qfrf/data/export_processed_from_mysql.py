from __future__ import annotations

import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Sequence

import pandas as pd
from sqlalchemy import create_engine, text

from qfrf.common.config import load_configs
from qfrf.common.logging import init_logger


def _mysql_cfg() -> Dict[str, object]:
    cfg = load_configs()
    mysql_cfg = cfg.get("mysql", {}) if isinstance(cfg, dict) else {}
    if not isinstance(mysql_cfg, dict):
        mysql_cfg = {}
    return {
        "host": os.getenv("MYSQL_HOST", str(mysql_cfg.get("host", "127.0.0.1"))),
        "port": int(os.getenv("MYSQL_PORT", str(mysql_cfg.get("port", 3306)))),
        "user": os.getenv("MYSQL_USER", str(mysql_cfg.get("user", "root"))),
        "password": os.getenv("MYSQL_PASSWORD", str(mysql_cfg.get("password", ""))),
        "database": os.getenv("MYSQL_DB", str(mysql_cfg.get("database", "qfrf_daily_bucket"))),
    }


def _engine():
    c = _mysql_cfg()
    url = f"mysql+pymysql://{c['user']}:{c['password']}@{c['host']}:{c['port']}/{c['database']}?charset=utf8mb4"
    return create_engine(url, pool_pre_ping=True, future=True)


def _ensure_clean_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _to_date_str(v: str) -> str:
    return pd.Timestamp(pd.to_datetime(v, errors="raise")).strftime("%Y-%m-%d")


def _next_date_str(v: str) -> str:
    return (pd.Timestamp(_to_date_str(v)) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")


def _existing_daily_dates(out_dir: Path) -> list[str]:
    out_dir = Path(out_dir)
    dates: set[str] = set()

    daily_root = out_dir / "daily_by_date"
    if daily_root.exists():
        for p in daily_root.glob("date=*"):
            if not p.is_dir():
                continue
            name = p.name
            if not name.startswith("date="):
                continue
            raw = name.split("date=", 1)[1].strip()
            if not raw:
                continue
            try:
                dates.add(_to_date_str(raw))
            except Exception:
                continue

    return sorted(dates)


def _existing_calendar_dates(out_dir: Path) -> list[str]:
    out_dir = Path(out_dir)
    dates: set[str] = set(_existing_daily_dates(out_dir))

    universe_root = out_dir / "universe"
    if universe_root.exists():
        for p in universe_root.glob("date=*.parquet"):
            if not p.is_file():
                continue
            name = p.name
            if not (name.startswith("date=") and name.endswith(".parquet")):
                continue
            raw = name[len("date=") : -len(".parquet")].strip()
            if not raw:
                continue
            try:
                dates.add(_to_date_str(raw))
            except Exception:
                continue

    return sorted(dates)


def _max_date(dates: Sequence[str]) -> Optional[str]:
    if not dates:
        return None
    return max(dates)


def _resolve_effective_start(mode: str, start: Optional[str], existing_max_date: Optional[str]) -> Optional[str]:
    if start:
        return _to_date_str(start)
    if str(mode).lower().strip() == "incremental" and existing_max_date:
        return _next_date_str(existing_max_date)
    return None



def _choose_benchmark_code(conn) -> str:
    c300 = conn.execute(text("SELECT COUNT(*) FROM benchmarks_raw WHERE code='sh.000300'")).scalar_one()
    if int(c300) > 0:
        return "sh.000300"
    c001 = conn.execute(text("SELECT COUNT(*) FROM benchmarks_raw WHERE code='sh.000001'")).scalar_one()
    if int(c001) > 0:
        return "sh.000001"
    row = conn.execute(text("SELECT code FROM benchmarks_raw LIMIT 1")).fetchone()
    if row is None:
        raise ValueError("benchmarks_raw is empty")
    return str(row[0])


def build_processed_from_mysql(
    out_dir: str | Path = "data/processed",
    mode: str = "incremental",
    start: Optional[str] = None,
    end: Optional[str] = None,
    min_history: int = 60,
    exclude_st: bool = True,
    require_trading: bool = True,
    workers: int = 4,
) -> Dict[str, object]:
    logger = init_logger("qfrf.data.build.processed")
    t0 = time.time()

    mode = str(mode).lower().strip()
    if mode not in {"full", "incremental"}:
        raise ValueError("mode must be 'full' or 'incremental'")

    auto_incremental = mode == "incremental" and start is None

    out_dir = Path(out_dir)
    daily_out_dir = out_dir / "daily_by_date"
    universe_out_dir = out_dir / "universe"
    calendar_out_file = out_dir / "calendar.parquet"
    reconcile_out_file = out_dir / "reconcile.json"

    out_dir.mkdir(parents=True, exist_ok=True)
    existing_daily_dates: list[str] = []
    existing_calendar_dates: list[str] = []
    existing_max_date: Optional[str] = None
    if mode == "full":
        _ensure_clean_dir(daily_out_dir)
        _ensure_clean_dir(universe_out_dir)
        if calendar_out_file.exists():
            calendar_out_file.unlink()
        if reconcile_out_file.exists():
            reconcile_out_file.unlink()
    else:
        daily_out_dir.mkdir(parents=True, exist_ok=True)
        universe_out_dir.mkdir(parents=True, exist_ok=True)
        existing_daily_dates = _existing_daily_dates(out_dir)
        existing_calendar_dates = _existing_calendar_dates(out_dir)
        existing_max_date = _max_date(existing_daily_dates)

    start_ts = _resolve_effective_start(mode=mode, start=start, existing_max_date=existing_max_date)
    end_ts = _to_date_str(end) if end else None
    effective_start = start_ts
    effective_end = end_ts

    stats: Dict[str, object] = {
        "input_files": None,
        "input_rows": 0,
        "output_rows": 0,
        "dropped_bad_rows": 0,
        "duplicated_rows": 0,
        "min_date": None,
        "max_date": None,
        "unique_symbols": 0,
        "elapsed_seconds": None,
        "mode": mode,
        "existing_max_date": existing_max_date,
        "effective_start": effective_start,
        "effective_end": effective_end,
        "auto_incremental": bool(auto_incremental),
    }

    engine = _engine()
    history_count: Dict[str, int] = {}
    all_symbols = set()
    written_stock_dates: list[str] = []

    date_to_df: Dict[str, pd.DataFrame] = {}

    with engine.connect() as conn:
        if mode == "incremental" and start_ts:
            hist_df = pd.read_sql_query(
                text(
                    """
                    SELECT `code` AS symbol, COUNT(DISTINCT `date`) AS cnt
                    FROM daily_quotes_raw
                    WHERE `date` < :start_date
                    GROUP BY `code`
                    """
                ),
                conn,
                params={"start_date": start_ts},
            )
            if not hist_df.empty:
                for _, row in hist_df.iterrows():
                    sym = str(row.get("symbol", "")).strip()
                    if not sym:
                        continue
                    try:
                        history_count[sym] = int(row.get("cnt", 0) or 0)
                    except Exception:
                        continue

        params = {}
        where_parts = []
        if start_ts:
            where_parts.append("`date` >= :start_date")
            params["start_date"] = start_ts
        if end_ts:
            where_parts.append("`date` <= :end_date")
            params["end_date"] = end_ts
        where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

        date_rows = conn.execute(
            text(f"SELECT DISTINCT `date` FROM daily_quotes_raw {where_sql} ORDER BY `date`"),
            params,
        ).fetchall()
        dates = [pd.Timestamp(r[0]).strftime("%Y-%m-%d") for r in date_rows if r[0] is not None]
        if not dates and mode == "full":
            raise ValueError("No rows found in daily_quotes_raw for requested range")

        benchmark_code = _choose_benchmark_code(conn)
        calendar_stock_dates = sorted(set(existing_calendar_dates).union(dates))
        if calendar_stock_dates:
            bench_df = pd.read_sql_query(
                text(
                    """
                    SELECT DISTINCT `date` AS date
                    FROM benchmarks_raw
                    WHERE code=:code AND `date` BETWEEN :start_date AND :end_date
                    ORDER BY `date`
                    """
                ),
                conn,
                params={
                    "code": benchmark_code,
                    "start_date": min(calendar_stock_dates),
                    "end_date": max(calendar_stock_dates),
                },
            )
            bench_dates = set(
                pd.to_datetime(bench_df["date"], errors="coerce").dropna().dt.strftime("%Y-%m-%d").tolist()
            )
        else:
            bench_dates = set()

        day_sql = text(
            """
            SELECT
              `date` AS date,
              `code` AS symbol,
              `open`,`high`,`low`,`close`,
              `preclose` AS pre_close,
              `volume`,`amount`,
              `adjustflag` AS adjust_flag,
              `turn` AS turnover,
              `tradestatus` AS trade_status,
              `pctChg` AS pct_chg,
              `peTTM` AS pe_ttm,
              `pbMRQ` AS pb_mrq,
              `psTTM` AS ps_ttm,
              `pcfNcfTTM` AS pcf_ncf_ttm,
              `isST` AS is_st
            FROM daily_quotes_raw
            WHERE `date` = :trade_date
            ORDER BY `code`
            """
        )

        def _fetch_one_day(trade_date: str) -> tuple[str, pd.DataFrame]:
            with engine.connect() as worker_conn:
                df = pd.read_sql_query(day_sql, worker_conn, params={"trade_date": trade_date})
            return trade_date, df

        if workers and workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [executor.submit(_fetch_one_day, d) for d in dates]
                for fut in futures:
                    d, df = fut.result()
                    date_to_df[d] = df
        else:
            for d in dates:
                td, df = _fetch_one_day(d)
                date_to_df[td] = df

        existing_daily_set = set(existing_daily_dates)
        for d in dates:
            if auto_incremental and d in existing_daily_set:
                continue
            df = date_to_df.get(d, pd.DataFrame())
            if df.empty:
                continue

            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            before = len(df)
            df = df.dropna(subset=["date", "symbol"])
            stats["dropped_bad_rows"] = int(stats["dropped_bad_rows"]) + (before - len(df))

            before_dedup = len(df)
            df = df.drop_duplicates(subset=["date", "symbol"], keep="last")
            stats["duplicated_rows"] = int(stats["duplicated_rows"]) + (before_dedup - len(df))

            if df.empty:
                continue

            date_str = pd.Timestamp(df["date"].iloc[0]).strftime("%Y-%m-%d")
            part_dir = daily_out_dir / f"date={date_str}"
            if part_dir.exists() and not auto_incremental:
                shutil.rmtree(part_dir)
            part_dir.mkdir(parents=True, exist_ok=True)
            df.to_parquet(part_dir / "part-00000.parquet", index=False)

            stats["input_rows"] = int(stats["input_rows"]) + len(df)
            stats["output_rows"] = int(stats["output_rows"]) + len(df)
            all_symbols.update(df["symbol"].astype(str).unique().tolist())
            written_stock_dates.append(date_str)

            prev_counts = df["symbol"].astype(str).map(history_count).fillna(0).astype("int64")
            curr_counts = prev_counts + 1
            for sym, cnt in zip(df["symbol"].astype(str), curr_counts):
                history_count[sym] = int(cnt)

            mask = curr_counts >= int(min_history)
            if require_trading:
                mask &= df["trade_status"] == 1
            if exclude_st:
                mask &= df["is_st"] == 0
            mask &= df["volume"] > 0
            mask &= df["close"] > 0

            uni_df = df.loc[mask, ["date", "symbol"]].copy()
            uni_df.to_parquet(universe_out_dir / f"date={date_str}.parquet", index=False)

    common_calendar = sorted(set(existing_calendar_dates).union(written_stock_dates).intersection(bench_dates))
    cal_df = pd.DataFrame({"date": pd.to_datetime(common_calendar, errors="coerce")}).dropna()
    cal_df.to_parquet(calendar_out_file, index=False)

    stats["min_date"] = min(common_calendar) if common_calendar else None
    stats["max_date"] = max(common_calendar) if common_calendar else None
    stats["unique_symbols"] = len(all_symbols)
    stats["elapsed_seconds"] = round(time.time() - t0, 3)

    reconcile = {
        "build_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "config_snapshot": {
            "source": "mysql",
            "out_dir": str(out_dir),
            "mode": mode,
            "start": start,
            "end": end,
            "effective_start": effective_start,
            "effective_end": effective_end,
            "min_history": int(min_history),
            "exclude_st": bool(exclude_st),
            "require_trading": bool(require_trading),
            "workers": int(workers),
        },
        "stats": stats,
    }
    reconcile_out_file.write_text(json.dumps(reconcile, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("processed build done: %s", stats)
    return stats
