from __future__ import annotations

import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

import baostock as bs
import pandas as pd
from sqlalchemy import text

from qfrf.common.logging import init_logger
from qfrf.common.mysql import mysql_engine
from qfrf.common.stock import is_a_share_code, iter_baostock_rs, resolve_a_share_stock_list
from qfrf.common.checkpoint import CheckpointStore

DAILY_FIELDS = [
    "date",
    "code",
    "open",
    "high",
    "low",
    "close",
    "preclose",
    "volume",
    "amount",
    "adjustflag",
    "turn",
    "tradestatus",
    "pctChg",
    "peTTM",
    "pbMRQ",
    "psTTM",
    "pcfNcfTTM",
    "isST",
]
BENCH_FIELDS = ["date", "code", "open", "high", "low", "close", "preclose", "volume", "amount", "pctChg"]
DEFAULT_BENCHMARKS = ["sh.000001", "sh.000300", "sh.000852", "sz.399006"]
DEFAULT_START_DATE = "2018-01-01"


def _print_progress(
    done: int,
    total: int,
    ok: int,
    failed: int,
    elapsed_seconds: float,
    *,
    avg_done: int | None = None,
    prefix: str = "Progress",
) -> None:
    if total <= 0:
        return
    width = 30
    ratio = min(max(done / total, 0.0), 1.0)
    filled = int(width * ratio)
    bar = "#" * filled + "-" * (width - filled)
    base_done = int(done) if avg_done is None else int(avg_done)
    avg = (elapsed_seconds / base_done) if base_done > 0 else 0.0
    eta = avg * (total - done)
    msg = (
        f"\r{prefix} [{bar}] {done}/{total} ({ratio * 100:6.2f}%) "
        f"ok={ok} failed={failed} avg={avg:.3f}s/stock eta={eta:.1f}s"
    )
    print(msg, end="", flush=True)
    if done >= total:
        print("")


@dataclass
class BuildStats:
    mode: str
    start: Optional[str]
    end: str
    daily_symbols_total: int = 0
    daily_symbols_updated: int = 0
    daily_rows_fetched: int = 0
    benchmark_symbols_total: int = 0
    benchmark_symbols_updated: int = 0
    benchmark_rows_fetched: int = 0
    failed_symbols: int = 0
    elapsed_seconds: float = 0.0
    build_timestamp_utc: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "mode": self.mode,
            "start": self.start,
            "end": self.end,
            "daily_symbols_total": self.daily_symbols_total,
            "daily_symbols_updated": self.daily_symbols_updated,
            "daily_rows_fetched": self.daily_rows_fetched,
            "benchmark_symbols_total": self.benchmark_symbols_total,
            "benchmark_symbols_updated": self.benchmark_symbols_updated,
            "benchmark_rows_fetched": self.benchmark_rows_fetched,
            "failed_symbols": self.failed_symbols,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "build_timestamp_utc": self.build_timestamp_utc,
        }


def _checkpoint_signature(
    mode: str,
    start: Optional[str],
    end: str,
    frequency: str,
    adjustflag: str,
    daily_symbols: Optional[Sequence[str]],
    benchmark_symbols: Optional[Sequence[str]],
    max_symbols: int,
) -> Dict[str, object]:
    daily = sorted({str(s).strip() for s in (daily_symbols or []) if str(s).strip()})
    bench = sorted({str(s).strip() for s in (benchmark_symbols or []) if str(s).strip()})
    return {
        "mode": str(mode).lower(),
        "start": str(start) if start is not None else None,
        "end": str(end),
        "frequency": str(frequency),
        "adjustflag": str(adjustflag),
        "daily_symbols": daily or None,
        "benchmark_symbols": bench or None,
        "max_symbols": int(max_symbols),
    }


def _signature_hash(signature: Dict[str, object]) -> str:
    payload = json.dumps(signature, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d")


def _fmt_date(value: datetime) -> str:
    return value.strftime("%Y-%m-%d")


def _query_history(code: str, fields: Sequence[str], start_date: str, end_date: str, frequency: str, adjustflag: str) -> pd.DataFrame:
    rs = bs.query_history_k_data_plus(
        code=code,
        fields=",".join(fields),
        start_date=start_date,
        end_date=end_date,
        frequency=frequency,
        adjustflag=adjustflag,
    )
    if rs.error_code != "0":
        raise RuntimeError(f"query failed {code}: {rs.error_code} {rs.error_msg}")
    df = iter_baostock_rs(rs)
    if df.empty:
        return df

    # Strict fetch contract: raw response must not contain missing values.
    check_df = df.replace("", pd.NA)
    bad_cols = [c for c in check_df.columns if check_df[c].isna().any()]
    if bad_cols:
        raise RuntimeError(f"raw data contains missing values for {code}, columns={bad_cols}")
    return df


def _existing_codes(conn, table_name: str, only_a_share: bool = True) -> List[str]:
    rows = conn.execute(text(f"SELECT DISTINCT `code` FROM {table_name} ORDER BY `code`")).fetchall()
    codes = [str(r[0]) for r in rows if r and r[0] is not None]
    if only_a_share:
        codes = [c for c in codes if is_a_share_code(c)]
    return codes


def _ensure_tables(conn) -> None:
    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS daily_quotes_raw (
              `date` DATE NOT NULL,
              `code` VARCHAR(16) NOT NULL,
              `open` DOUBLE NULL,
              `high` DOUBLE NULL,
              `low` DOUBLE NULL,
              `close` DOUBLE NULL,
              `preclose` DOUBLE NULL,
              `volume` BIGINT NULL,
              `amount` DOUBLE NULL,
              `adjustflag` TINYINT NULL,
              `turn` DOUBLE NULL,
              `tradestatus` TINYINT NULL,
              `pctChg` DOUBLE NULL,
              `peTTM` DOUBLE NULL,
              `pbMRQ` DOUBLE NULL,
              `psTTM` DOUBLE NULL,
              `pcfNcfTTM` DOUBLE NULL,
              `isST` TINYINT NULL,
              UNIQUE KEY uk_date_code (`date`,`code`),
              KEY idx_code (`code`),
              KEY idx_date (`date`)
            ) ENGINE=InnoDB
            """
        )
    )
    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS benchmarks_raw (
              `date` DATE NOT NULL,
              `code` VARCHAR(16) NOT NULL,
              `open` DOUBLE NULL,
              `high` DOUBLE NULL,
              `low` DOUBLE NULL,
              `close` DOUBLE NULL,
              `preclose` DOUBLE NULL,
              `volume` BIGINT NULL,
              `amount` DOUBLE NULL,
              `pctChg` DOUBLE NULL,
              UNIQUE KEY uk_date_code (`date`,`code`),
              KEY idx_code (`code`),
              KEY idx_date (`date`)
            ) ENGINE=InnoDB
            """
        )
    )


def _truncate_if_full(conn, mode: str) -> None:
    if mode.lower() != "full":
        return
    conn.execute(text("TRUNCATE TABLE daily_quotes_raw"))
    conn.execute(text("TRUNCATE TABLE benchmarks_raw"))


def _last_date_for_code(conn, table_name: str, code: str) -> Optional[str]:
    row = conn.execute(
        text(f"SELECT MAX(`date`) AS max_date FROM {table_name} WHERE `code`=:code"),
        {"code": code},
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return str(row[0])


def _normalize_df(df: pd.DataFrame, fields: Sequence[str]) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    out = out[[c for c in fields if c in out.columns]]
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    out = out.dropna(subset=["date", "code"])
    out["code"] = out["code"].astype(str).str.strip()
    out = out[out["code"] != ""]

    numeric_cols = [c for c in out.columns if c not in ("date", "code")]
    for col in numeric_cols:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    if out[numeric_cols].isna().any().any():
        bad_cols = out[numeric_cols].columns[out[numeric_cols].isna().any()].tolist()
        raise RuntimeError(f"normalized data still has NaN columns={bad_cols}")

    out = out.drop_duplicates(subset=["date", "code"], keep="last")
    return out


def _upsert_dataframe(conn, table_name: str, df: pd.DataFrame, columns: Sequence[str]) -> int:
    if df.empty:
        return 0
    col_sql = ", ".join(f"`{c}`" for c in columns)
    value_sql = ", ".join(f":{c}" for c in columns)
    update_sql = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in columns if c not in ("date", "code"))
    sql = text(f"INSERT INTO {table_name} ({col_sql}) VALUES ({value_sql}) ON DUPLICATE KEY UPDATE {update_sql}")
    payload = df[columns].copy()
    payload = payload.where(pd.notna(payload), None)
    records = payload.to_dict(orient="records")

    total = 0
    chunk = 2000
    for i in range(0, len(records), chunk):
        batch = records[i : i + chunk]
        conn.execute(sql, batch)
        total += len(batch)
    return total


def _insert_ignore_dataframe(conn, table_name: str, df: pd.DataFrame, columns: Sequence[str]) -> int:
    if df.empty:
        return 0
    col_sql = ", ".join(f"`{c}`" for c in columns)
    value_sql = ", ".join(f":{c}" for c in columns)
    sql = text(f"INSERT IGNORE INTO {table_name} ({col_sql}) VALUES ({value_sql})")
    payload = df[columns].copy()
    payload = payload.where(pd.notna(payload), None)
    records = payload.to_dict(orient="records")

    total = 0
    chunk = 2000
    for i in range(0, len(records), chunk):
        batch = records[i : i + chunk]
        conn.execute(sql, batch)
        total += len(batch)
    return total


def _effective_start(
    conn,
    table_name: str,
    code: str,
    mode: str,
    user_start: Optional[str],
) -> str:
    if mode.lower() == "full":
        return user_start or DEFAULT_START_DATE

    db_last = _last_date_for_code(conn, table_name, code)
    inc_start = None
    if db_last:
        inc_start = _fmt_date(_parse_date(db_last) + timedelta(days=1))

    if user_start and inc_start:
        return max(user_start, inc_start)
    if user_start:
        return user_start
    if inc_start:
        return inc_start
    return DEFAULT_START_DATE


def _login_with_retry(retries: int, retry_wait: float):
    last = None
    for i in range(max(1, retries)):
        rs = bs.login()
        if rs.error_code == "0":
            return rs
        last = rs
        if i < retries - 1:
            time.sleep(retry_wait)
    return last


def _query_with_retry(
    code: str,
    fields: Sequence[str],
    start_date: str,
    end_date: str,
    frequency: str,
    adjustflag: str,
    query_retries: int,
    retry_wait: float,
) -> pd.DataFrame:
    last_exc: Optional[Exception] = None
    for i in range(max(1, query_retries)):
        try:
            return _query_history(
                code=code,
                fields=fields,
                start_date=start_date,
                end_date=end_date,
                frequency=frequency,
                adjustflag=adjustflag,
            )
        except Exception as exc:
            last_exc = exc
            if i < query_retries - 1:
                time.sleep(retry_wait)
    if last_exc is not None:
        raise last_exc
    return pd.DataFrame()


def _query_history_worker(
    code: str,
    fields: Sequence[str],
    start_date: str,
    end_date: str,
    frequency: str,
    adjustflag: str,
    query_retries: int,
    retry_wait: float,
    login_retries: int,
) -> pd.DataFrame:
    """Isolated process worker: login/query/logout per task for safer parallel fetch."""
    login_rs = _login_with_retry(retries=login_retries, retry_wait=retry_wait)
    if login_rs.error_code != "0":
        raise RuntimeError(f"baostock login failed: {login_rs.error_code} {login_rs.error_msg}")
    try:
        return _query_with_retry(
            code=code,
            fields=fields,
            start_date=start_date,
            end_date=end_date,
            frequency=frequency,
            adjustflag=adjustflag,
            query_retries=query_retries,
            retry_wait=retry_wait,
        )
    finally:
        try:
            bs.logout()
        except Exception:
            pass


def build_processed_data(
    mode: str = "incremental",
    start: Optional[str] = None,
    end: Optional[str] = None,
    frequency: str = "d",
    adjustflag: str = "3",
    daily_symbols: Optional[Sequence[str]] = None,
    benchmark_symbols: Optional[Sequence[str]] = None,
    max_symbols: int = 0,
    workers: int = 1,
    login_retries: int = 3,
    retry_wait: float = 2.0,
    query_retries: int = 2,
    checkpoint_enabled: bool = True,
    checkpoint_dir: str | Path = "artifacts/ingestion_checkpoints",
    checkpoint_flush_every: int = 50,
    resume: bool = True,
) -> Dict[str, object]:
    """
    Build data directly from Baostock into MySQL.

    mode:
      - full: truncate and reload from scratch
      - incremental: append new dates based on max(date) per symbol
    """
    if mode.lower() not in {"full", "incremental"}:
        raise ValueError("mode must be 'full' or 'incremental'")

    logger = init_logger("qfrf.data.build.mysql")
    t0 = time.time()

    end_date = end or datetime.today().strftime("%Y-%m-%d")
    _ = _parse_date(end_date)
    if start:
        _ = _parse_date(start)

    stats = BuildStats(mode=mode.lower(), start=start, end=end_date)
    daily_query_seconds = 0.0
    daily_normalize_seconds = 0.0
    daily_upsert_seconds = 0.0
    bench_query_seconds = 0.0
    bench_normalize_seconds = 0.0
    bench_upsert_seconds = 0.0

    if mode.lower() == "incremental" and start is None:
        default_start = _fmt_date(_parse_date(end_date) - timedelta(days=7))
        start = default_start
        stats.start = default_start

    signature = _checkpoint_signature(
        mode=mode,
        start=start,
        end=end_date,
        frequency=frequency,
        adjustflag=adjustflag,
        daily_symbols=daily_symbols,
        benchmark_symbols=benchmark_symbols,
        max_symbols=max_symbols,
    )
    sig_hash = _signature_hash(signature)[:10]
    checkpoint_path = Path(checkpoint_dir) / f"{mode.lower()}_{end_date}_{sig_hash}.json"
    checkpoint = CheckpointStore(
        path=checkpoint_path,
        signature=signature,
        enabled=bool(checkpoint_enabled),
        flush_every=int(checkpoint_flush_every),
    )

    login_rs = _login_with_retry(retries=login_retries, retry_wait=retry_wait)
    if login_rs.error_code != "0":
        raise RuntimeError(f"baostock login failed: {login_rs.error_code} {login_rs.error_msg}")
    engine = mysql_engine()
    try:
        with engine.begin() as conn:
            _ensure_tables(conn)
            _truncate_if_full(conn, mode)

        with engine.connect() as conn:
            if daily_symbols:
                daily_codes = sorted(set(str(s).strip() for s in daily_symbols if str(s).strip()))
                daily_codes = [c for c in daily_codes if is_a_share_code(c)]
            elif mode.lower() == "incremental":
                daily_codes = _existing_codes(conn, "daily_quotes_raw", only_a_share=True)
            else:
                daily_codes = resolve_a_share_stock_list(end_date)
            bs.logout()

            if max_symbols > 0:
                daily_codes = daily_codes[:max_symbols]
            stats.daily_symbols_total = len(daily_codes)

            logger.info("daily symbols to fetch: %s", len(daily_codes))
            daily_plan = []
            for code in daily_codes:
                if mode.lower() == "incremental":
                    sdate = str(start)
                else:
                    sdate = _effective_start(conn, "daily_quotes_raw", code, mode=mode, user_start=start)
                if sdate > end_date:
                    continue
                daily_plan.append((code, sdate))

            if benchmark_symbols:
                bench_codes = sorted(set(str(s).strip() for s in benchmark_symbols if str(s).strip()))
            elif mode.lower() == "incremental":
                bench_codes = _existing_codes(conn, "benchmarks_raw", only_a_share=False)
            else:
                bench_codes = list(DEFAULT_BENCHMARKS)
            if max_symbols > 0:
                bench_codes = bench_codes[:max_symbols]
            stats.benchmark_symbols_total = len(bench_codes)

            logger.info("benchmark symbols to fetch: %s", len(bench_codes))
            bench_plan = []
            for code in bench_codes:
                if mode.lower() == "incremental":
                    sdate = str(start)
                else:
                    sdate = _effective_start(conn, "benchmarks_raw", code, mode=mode, user_start=start)
                if sdate > end_date:
                    continue
                bench_plan.append((code, sdate))

            skipped_daily = 0
            skipped_bench = 0
            if resume and checkpoint_enabled:
                daily_done = checkpoint.done_set("daily")
                bench_done = checkpoint.done_set("benchmark")
                if daily_done:
                    before = len(daily_plan)
                    daily_plan = [(c, s) for (c, s) in daily_plan if c not in daily_done]
                    skipped_daily = before - len(daily_plan)
                if bench_done:
                    before = len(bench_plan)
                    bench_plan = [(c, s) for (c, s) in bench_plan if c not in bench_done]
                    skipped_bench = before - len(bench_plan)

            total_tasks = len(daily_plan) + len(bench_plan) + skipped_daily + skipped_bench
            done_tasks = skipped_daily + skipped_bench
            runtime_done = 0
            progress_t0 = time.perf_counter()
            if done_tasks > 0:
                _print_progress(
                    done=done_tasks,
                    total=total_tasks,
                    ok=stats.daily_symbols_updated + stats.benchmark_symbols_updated + skipped_daily + skipped_bench,
                    failed=stats.failed_symbols,
                    elapsed_seconds=time.perf_counter() - progress_t0,
                    avg_done=runtime_done,
                    prefix="Resuming",
                )
            try:
                conn.commit()
            except Exception:
                pass

            if int(workers) > 1:
                daily_t0 = time.perf_counter()
                with ProcessPoolExecutor(max_workers=int(workers)) as ex:
                    fut_map = {
                        ex.submit(
                            _query_history_worker,
                            code,
                            DAILY_FIELDS,
                            sdate,
                            end_date,
                            frequency,
                            adjustflag,
                            query_retries,
                            retry_wait,
                            login_retries,
                        ): code
                        for code, sdate in daily_plan
                    }
                    for fut in as_completed(fut_map):
                        code = fut_map[fut]
                        try:
                            df = fut.result()
                            if df.empty:
                                checkpoint.mark_done("daily", code)
                                continue
                            t_norm = time.perf_counter()
                            df = _normalize_df(df, DAILY_FIELDS)
                            daily_normalize_seconds += time.perf_counter() - t_norm
                            if df.empty:
                                checkpoint.mark_done("daily", code)
                                continue
                            t_upsert = time.perf_counter()
                            if mode.lower() == "incremental":
                                written = _insert_ignore_dataframe(conn, "daily_quotes_raw", df, DAILY_FIELDS)
                            else:
                                written = _upsert_dataframe(conn, "daily_quotes_raw", df, DAILY_FIELDS)
                            try:
                                conn.commit()
                            except Exception:
                                pass
                            daily_upsert_seconds += time.perf_counter() - t_upsert
                            stats.daily_symbols_updated += 1
                            stats.daily_rows_fetched += written
                            checkpoint.mark_done("daily", code)
                        except Exception as exc:
                            stats.failed_symbols += 1
                            logger.error("daily fetch failed for %s: %s", code, exc)
                            checkpoint.mark_failed("daily", code, str(exc))
                        finally:
                            done_tasks += 1
                            runtime_done += 1
                            _print_progress(
                                done=done_tasks,
                                total=total_tasks,
                                ok=stats.daily_symbols_updated + stats.benchmark_symbols_updated + skipped_daily + skipped_bench,
                                failed=stats.failed_symbols,
                                elapsed_seconds=time.perf_counter() - progress_t0,
                                avg_done=runtime_done,
                                prefix="Loading",
                            )
                daily_query_seconds += time.perf_counter() - daily_t0
            else:
                login_rs = _login_with_retry(retries=login_retries, retry_wait=retry_wait)
                if login_rs.error_code != "0":
                    raise RuntimeError(f"baostock login failed: {login_rs.error_code} {login_rs.error_msg}")
                try:
                    for code, sdate in daily_plan:
                        try:
                            t_query = time.perf_counter()
                            df = _query_with_retry(
                                code=code,
                                fields=DAILY_FIELDS,
                                start_date=sdate,
                                end_date=end_date,
                                frequency=frequency,
                                adjustflag=adjustflag,
                                query_retries=query_retries,
                                retry_wait=retry_wait,
                            )
                            daily_query_seconds += time.perf_counter() - t_query
                            if df.empty:
                                checkpoint.mark_done("daily", code)
                                continue
                            t_norm = time.perf_counter()
                            df = _normalize_df(df, DAILY_FIELDS)
                            daily_normalize_seconds += time.perf_counter() - t_norm
                            if df.empty:
                                checkpoint.mark_done("daily", code)
                                continue
                            t_upsert = time.perf_counter()
                            if mode.lower() == "incremental":
                                written = _insert_ignore_dataframe(conn, "daily_quotes_raw", df, DAILY_FIELDS)
                            else:
                                written = _upsert_dataframe(conn, "daily_quotes_raw", df, DAILY_FIELDS)
                            try:
                                conn.commit()
                            except Exception:
                                pass
                            daily_upsert_seconds += time.perf_counter() - t_upsert
                            stats.daily_symbols_updated += 1
                            stats.daily_rows_fetched += written
                            checkpoint.mark_done("daily", code)
                        except Exception as exc:
                            stats.failed_symbols += 1
                            logger.error("daily fetch failed for %s: %s", code, exc)
                            checkpoint.mark_failed("daily", code, str(exc))
                        finally:
                            done_tasks += 1
                            runtime_done += 1
                            _print_progress(
                                done=done_tasks,
                                total=total_tasks,
                                ok=stats.daily_symbols_updated + stats.benchmark_symbols_updated + skipped_daily + skipped_bench,
                                failed=stats.failed_symbols,
                                elapsed_seconds=time.perf_counter() - progress_t0,
                                avg_done=runtime_done,
                                prefix="Loading",
                            )
                            if done_tasks % 100 == 0:
                                logger.info(
                                    "timing daily@%s: query=%.1fs normalize=%.1fs upsert=%.1fs",
                                    done_tasks,
                                    daily_query_seconds,
                                    daily_normalize_seconds,
                                    daily_upsert_seconds,
                                )
                finally:
                    bs.logout()

            if int(workers) > 1:
                bench_t0 = time.perf_counter()
                with ProcessPoolExecutor(max_workers=int(workers)) as ex:
                    fut_map = {
                        ex.submit(
                            _query_history_worker,
                            code,
                            BENCH_FIELDS,
                            sdate,
                            end_date,
                            frequency,
                            adjustflag,
                            query_retries,
                            retry_wait,
                            login_retries,
                        ): code
                        for code, sdate in bench_plan
                    }
                    for fut in as_completed(fut_map):
                        code = fut_map[fut]
                        try:
                            df = fut.result()
                            if df.empty:
                                checkpoint.mark_done("benchmark", code)
                                continue
                            t_norm = time.perf_counter()
                            df = _normalize_df(df, BENCH_FIELDS)
                            bench_normalize_seconds += time.perf_counter() - t_norm
                            if df.empty:
                                checkpoint.mark_done("benchmark", code)
                                continue
                            t_upsert = time.perf_counter()
                            if mode.lower() == "incremental":
                                written = _insert_ignore_dataframe(conn, "benchmarks_raw", df, BENCH_FIELDS)
                            else:
                                written = _upsert_dataframe(conn, "benchmarks_raw", df, BENCH_FIELDS)
                            try:
                                conn.commit()
                            except Exception:
                                pass
                            bench_upsert_seconds += time.perf_counter() - t_upsert
                            stats.benchmark_symbols_updated += 1
                            stats.benchmark_rows_fetched += written
                            checkpoint.mark_done("benchmark", code)
                        except Exception as exc:
                            stats.failed_symbols += 1
                            logger.error("benchmark fetch failed for %s: %s", code, exc)
                            checkpoint.mark_failed("benchmark", code, str(exc))
                        finally:
                            done_tasks += 1
                            runtime_done += 1
                            _print_progress(
                                done=done_tasks,
                                total=total_tasks,
                                ok=stats.daily_symbols_updated + stats.benchmark_symbols_updated + skipped_daily + skipped_bench,
                                failed=stats.failed_symbols,
                                elapsed_seconds=time.perf_counter() - progress_t0,
                                avg_done=runtime_done,
                                prefix="Loading",
                            )
                bench_query_seconds += time.perf_counter() - bench_t0
            else:
                login_rs = _login_with_retry(retries=login_retries, retry_wait=retry_wait)
                if login_rs.error_code != "0":
                    raise RuntimeError(f"baostock login failed: {login_rs.error_code} {login_rs.error_msg}")
                try:
                    for code, sdate in bench_plan:
                        try:
                            t_query = time.perf_counter()
                            df = _query_with_retry(
                                code=code,
                                fields=BENCH_FIELDS,
                                start_date=sdate,
                                end_date=end_date,
                                frequency=frequency,
                                adjustflag=adjustflag,
                                query_retries=query_retries,
                                retry_wait=retry_wait,
                            )
                            bench_query_seconds += time.perf_counter() - t_query
                            if df.empty:
                                checkpoint.mark_done("benchmark", code)
                                continue
                            t_norm = time.perf_counter()
                            df = _normalize_df(df, BENCH_FIELDS)
                            bench_normalize_seconds += time.perf_counter() - t_norm
                            if df.empty:
                                checkpoint.mark_done("benchmark", code)
                                continue
                            t_upsert = time.perf_counter()
                            if mode.lower() == "incremental":
                                written = _insert_ignore_dataframe(conn, "benchmarks_raw", df, BENCH_FIELDS)
                            else:
                                written = _upsert_dataframe(conn, "benchmarks_raw", df, BENCH_FIELDS)
                            try:
                                conn.commit()
                            except Exception:
                                pass
                            bench_upsert_seconds += time.perf_counter() - t_upsert
                            stats.benchmark_symbols_updated += 1
                            stats.benchmark_rows_fetched += written
                            checkpoint.mark_done("benchmark", code)
                        except Exception as exc:
                            stats.failed_symbols += 1
                            logger.error("benchmark fetch failed for %s: %s", code, exc)
                            checkpoint.mark_failed("benchmark", code, str(exc))
                        finally:
                            done_tasks += 1
                            runtime_done += 1
                            _print_progress(
                                done=done_tasks,
                                total=total_tasks,
                                ok=stats.daily_symbols_updated + stats.benchmark_symbols_updated + skipped_daily + skipped_bench,
                                failed=stats.failed_symbols,
                                elapsed_seconds=time.perf_counter() - progress_t0,
                                avg_done=runtime_done,
                                prefix="Loading",
                            )
                finally:
                    bs.logout()
    finally:
        try:
            checkpoint.flush(force=True)
        except Exception:
            pass
        try:
            bs.logout()
        except Exception:
            pass

    stats.elapsed_seconds = time.time() - t0
    stats.build_timestamp_utc = datetime.now(timezone.utc).isoformat()
    out = stats.to_dict()
    out["timing"] = {
        "daily_query_seconds": round(daily_query_seconds, 3),
        "daily_normalize_seconds": round(daily_normalize_seconds, 3),
        "daily_upsert_seconds": round(daily_upsert_seconds, 3),
        "bench_query_seconds": round(bench_query_seconds, 3),
        "bench_normalize_seconds": round(bench_normalize_seconds, 3),
        "bench_upsert_seconds": round(bench_upsert_seconds, 3),
    }
    out["checkpoint"] = {
        "enabled": bool(checkpoint_enabled),
        "resume": bool(resume),
        "path": str(checkpoint_path),
        "signature_hash": sig_hash,
    }
    logger.info("build finished: %s", out)
    return out


def parse_build_args(argv: Optional[Sequence[str]] = None):
    parser = __import__("argparse").ArgumentParser(description="Build MySQL data directly from Baostock")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD, default today")
    parser.add_argument("--frequency", default="d")
    parser.add_argument("--adjustflag", default="3")
    parser.add_argument("--daily_symbols", default=None, help="Comma-separated symbols")
    parser.add_argument("--benchmark_symbols", default=",".join(DEFAULT_BENCHMARKS), help="Comma-separated symbols")
    parser.add_argument("--max_symbols", type=int, default=0, help="Limit symbols for testing")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent workers for symbol fetch")
    parser.add_argument("--login_retries", type=int, default=3)
    parser.add_argument("--retry_wait", type=float, default=2.0)
    parser.add_argument("--query_retries", type=int, default=2, help="Retries per symbol query")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_build_args(argv)
    daily_symbols = [s.strip() for s in args.daily_symbols.split(",") if s.strip()] if args.daily_symbols else None
    benchmark_symbols = [s.strip() for s in args.benchmark_symbols.split(",") if s.strip()]
    stats = build_processed_data(
        mode=args.mode,
        start=args.start,
        end=args.end,
        frequency=args.frequency,
        adjustflag=args.adjustflag,
        daily_symbols=daily_symbols,
        benchmark_symbols=benchmark_symbols,
        max_symbols=args.max_symbols,
        workers=args.workers,
        login_retries=args.login_retries,
        retry_wait=args.retry_wait,
        query_retries=args.query_retries,
    )
    print("build_processed_data done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
