from __future__ import annotations

import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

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
    start: Optional[str] = None,
    end: Optional[str] = None,
    min_history: int = 60,
    exclude_st: bool = True,
    require_trading: bool = True,
    workers: int = 4,
) -> Dict[str, object]:
    logger = init_logger("qfrf.data.build.processed")
    t0 = time.time()

    out_dir = Path(out_dir)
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

    start_ts = pd.to_datetime(start).strftime("%Y-%m-%d") if start else None
    end_ts = pd.to_datetime(end).strftime("%Y-%m-%d") if end else None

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
    }

    engine = _engine()
    history_count: Dict[str, int] = {}
    all_symbols = set()
    stock_dates = []

    date_to_df: Dict[str, pd.DataFrame] = {}

    with engine.connect() as conn:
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
        if not dates:
            raise ValueError("No rows found in daily_quotes_raw for requested range")

        benchmark_code = _choose_benchmark_code(conn)
        bench_df = pd.read_sql_query(
            text(
                """
                SELECT DISTINCT `date` AS date
                FROM benchmarks_raw
                WHERE code=:code
                ORDER BY `date`
                """
            ),
            conn,
            params={"code": benchmark_code},
        )
        bench_dates = set(pd.to_datetime(bench_df["date"], errors="coerce").dropna().dt.strftime("%Y-%m-%d").tolist())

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

        for d in dates:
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
            part_dir.mkdir(parents=True, exist_ok=True)
            df.to_parquet(part_dir / "part-00000.parquet", index=False)

            stats["input_rows"] = int(stats["input_rows"]) + len(df)
            stats["output_rows"] = int(stats["output_rows"]) + len(df)
            all_symbols.update(df["symbol"].astype(str).unique().tolist())
            stock_dates.append(date_str)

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

    common_calendar = sorted(set(stock_dates).intersection(bench_dates))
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
            "start": start,
            "end": end,
            "min_history": int(min_history),
            "exclude_st": bool(exclude_st),
            "require_trading": bool(require_trading),
        },
        "stats": stats,
    }
    reconcile_out_file.write_text(json.dumps(reconcile, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("processed build done: %s", stats)
    return stats
