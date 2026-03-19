from __future__ import annotations

import hashlib
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence

import baostock as bs
import pandas as pd
from sqlalchemy import text

from qfrf.common.logging import init_logger
from qfrf.common.mysql import mysql_engine
from qfrf.common.stock import is_a_share_code, iter_baostock_rs, resolve_a_share_stock_list

DEFAULT_START_YEAR = 2000


def _print_progress(
    done: int,
    total: int,
    ok: int,
    failed: int,
    elapsed_seconds: float,
    prefix: str = "Progress",
) -> None:
    if total <= 0:
        return
    width = 30
    ratio = min(max(done / total, 0.0), 1.0)
    filled = int(width * ratio)
    bar = "#" * filled + "-" * (width - filled)
    avg = (elapsed_seconds / done) if done > 0 else 0.0
    eta = avg * (total - done)
    msg = (
        f"\r{prefix} [{bar}] {done}/{total} ({ratio * 100:6.2f}%) "
        f"ok={ok} failed={failed} avg={avg:.3f}s/task eta={eta:.1f}s"
    )
    print(msg, end="", flush=True)
    if done >= total:
        print("")


@dataclass
class DividendBuildStats:
    mode: str
    year_type: str
    start_year: int
    end_year: int
    symbols_total: int = 0
    symbol_year_tasks: int = 0
    symbol_year_updated: int = 0
    symbol_year_skipped: int = 0
    rows_written: int = 0
    failed_tasks: int = 0
    elapsed_seconds: float = 0.0

    def to_dict(self) -> Dict[str, object]:
        return {
            "mode": self.mode,
            "year_type": self.year_type,
            "start_year": self.start_year,
            "end_year": self.end_year,
            "symbols_total": self.symbols_total,
            "symbol_year_tasks": self.symbol_year_tasks,
            "symbol_year_updated": self.symbol_year_updated,
            "symbol_year_skipped": self.symbol_year_skipped,
            "rows_written": self.rows_written,
            "failed_tasks": self.failed_tasks,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
        }


def _ensure_table(conn, table_name: str) -> None:
    conn.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
              `event_id` CHAR(32) NOT NULL,
              `code` VARCHAR(16) NOT NULL,
              `year` INT NOT NULL,
              `year_type` VARCHAR(16) NOT NULL,
              `dividPreNoticeDate` DATE NULL,
              `dividAgmPumDate` DATE NULL,
              `dividPlanAnnounceDate` DATE NULL,
              `dividPlanDate` DATE NULL,
              `dividRegistDate` DATE NULL,
              `dividOperateDate` DATE NULL,
              `dividPayDate` DATE NULL,
              `dividStockMarketDate` DATE NULL,
              `dividCashPsBeforeTax` DOUBLE NULL,
              `dividCashPsAfterTax` DOUBLE NULL,
              `dividStocksPs` DOUBLE NULL,
              `dividCashStock` VARCHAR(128) NULL,
              `dividReserveToStockPs` DOUBLE NULL,
              `raw_payload` TEXT NULL,
              `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              PRIMARY KEY (`event_id`),
              KEY idx_code (`code`),
              KEY idx_operate_date (`dividOperateDate`),
              KEY idx_year (`year`),
              KEY idx_year_type (`year_type`)
            ) ENGINE=InnoDB
            """
        )
    )


def _ensure_checkpoint_table(conn, checkpoint_table: str) -> None:
    conn.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS {checkpoint_table} (
              `code` VARCHAR(16) NOT NULL,
              `year` INT NOT NULL,
              `year_type` VARCHAR(16) NOT NULL,
              `status` VARCHAR(16) NOT NULL,
              `last_error` VARCHAR(512) NULL,
              `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              PRIMARY KEY (`code`,`year`,`year_type`),
              KEY idx_status (`status`),
              KEY idx_year_type (`year_type`)
            ) ENGINE=InnoDB
            """
        )
    )


def _load_done_tasks(
    conn,
    checkpoint_table: str,
    year_type: str,
    start_year: int,
    end_year: int,
) -> set[tuple[str, int]]:
    sql = text(
        f"""
        SELECT `code`,`year`
        FROM {checkpoint_table}
        WHERE `year_type`=:year_type
          AND `year` BETWEEN :start_year AND :end_year
          AND `status`='done'
        """
    )
    rows = conn.execute(
        sql,
        {"year_type": year_type, "start_year": int(start_year), "end_year": int(end_year)},
    ).fetchall()
    return {(str(r[0]), int(r[1])) for r in rows}


def _mark_task_status(
    conn,
    checkpoint_table: str,
    code: str,
    year: int,
    year_type: str,
    status: str,
    last_error: Optional[str] = None,
) -> None:
    conn.execute(
        text(
            f"""
            INSERT INTO {checkpoint_table} (`code`,`year`,`year_type`,`status`,`last_error`)
            VALUES (:code,:year,:year_type,:status,:last_error)
            ON DUPLICATE KEY UPDATE
              `status`=VALUES(`status`),
              `last_error`=VALUES(`last_error`)
            """
        ),
        {
            "code": str(code),
            "year": int(year),
            "year_type": str(year_type),
            "status": str(status),
            "last_error": (str(last_error)[:512] if last_error else None),
        },
    )


def _coalesce_value(row: pd.Series, candidates: Sequence[str], default=None):
    lower = {str(c).lower(): c for c in row.index}
    for c in candidates:
        real = lower.get(str(c).lower())
        if real is None:
            continue
        v = row[real]
        if pd.notna(v) and str(v) != "":
            return v
    return default


def _to_date(v):
    ts = pd.to_datetime(v, errors="coerce")
    if pd.isna(ts):
        return None
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _to_float(v):
    n = pd.to_numeric(v, errors="coerce")
    if pd.isna(n):
        return None
    return float(n)


def normalize_baostock_dividend_df(df: pd.DataFrame, code: str, year: int, year_type: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=[
                "event_id",
                "code",
                "year",
                "year_type",
                "dividPreNoticeDate",
                "dividAgmPumDate",
                "dividPlanAnnounceDate",
                "dividPlanDate",
                "dividRegistDate",
                "dividOperateDate",
                "dividPayDate",
                "dividStockMarketDate",
                "dividCashPsBeforeTax",
                "dividCashPsAfterTax",
                "dividStocksPs",
                "dividCashStock",
                "dividReserveToStockPs",
                "raw_payload",
            ]
        )

    rows: list[dict[str, object]] = []
    for _, r in df.iterrows():
        rec = {
            "code": str(code),
            "year": int(year),
            "year_type": str(year_type),
            "dividPreNoticeDate": _to_date(_coalesce_value(r, ["dividPreNoticeDate"])),
            "dividAgmPumDate": _to_date(_coalesce_value(r, ["dividAgmPumDate"])),
            "dividPlanAnnounceDate": _to_date(_coalesce_value(r, ["dividPlanAnnounceDate"])),
            "dividPlanDate": _to_date(_coalesce_value(r, ["dividPlanDate", "dividPlanPubDate"])),
            "dividRegistDate": _to_date(_coalesce_value(r, ["dividRegistDate"])),
            "dividOperateDate": _to_date(_coalesce_value(r, ["dividOperateDate", "operateDate", "ex_date"])),
            "dividPayDate": _to_date(_coalesce_value(r, ["dividPayDate"])),
            "dividStockMarketDate": _to_date(_coalesce_value(r, ["dividStockMarketDate"])),
            "dividCashPsBeforeTax": _to_float(_coalesce_value(r, ["dividCashPsBeforeTax", "cash_dividend"])),
            "dividCashPsAfterTax": _to_float(_coalesce_value(r, ["dividCashPsAfterTax"])),
            "dividStocksPs": _to_float(_coalesce_value(r, ["dividStocksPs", "stock_dividend"])),
            "dividCashStock": str(_coalesce_value(r, ["dividCashStock"], default=""))[:128],
            "dividReserveToStockPs": _to_float(_coalesce_value(r, ["dividReserveToStockPs", "stock_transfer"])),
            "raw_payload": r.to_json(force_ascii=False),
        }

        event_key = "|".join(
            [
                rec["code"],
                str(rec["year"]),
                rec["year_type"],
                str(rec["dividOperateDate"] or ""),
                str(rec["dividPlanDate"] or ""),
                str(rec["dividCashPsBeforeTax"] or ""),
                str(rec["dividStocksPs"] or ""),
                str(rec["dividReserveToStockPs"] or ""),
            ]
        )
        rec["event_id"] = hashlib.md5(event_key.encode("utf-8")).hexdigest()
        rows.append(rec)

    out = pd.DataFrame(rows)
    out = out.drop_duplicates(subset=["event_id"], keep="last").reset_index(drop=True)
    return out


def _upsert_dataframe(conn, table_name: str, df: pd.DataFrame, columns: Sequence[str]) -> int:
    if df.empty:
        return 0

    col_sql = ", ".join(f"`{c}`" for c in columns)
    val_sql = ", ".join(f":{c}" for c in columns)
    update_sql = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in columns if c != "event_id")
    sql = text(
        f"""
        INSERT INTO {table_name} ({col_sql}) VALUES ({val_sql})
        ON DUPLICATE KEY UPDATE {update_sql}
        """
    )

    payload = df[columns].copy()
    records = []
    for rec in payload.to_dict(orient="records"):
        clean = {}
        for k, v in rec.items():
            clean[k] = None if pd.isna(v) else v
        records.append(clean)

    total = 0
    chunk = 2000
    for i in range(0, len(records), chunk):
        batch = records[i : i + chunk]
        conn.execute(sql, batch)
        total += len(batch)
    return total


def _existing_codes(conn, daily_table: str = "daily_quotes_raw") -> List[str]:
    rows = conn.execute(text(f"SELECT DISTINCT `code` FROM {daily_table} ORDER BY `code`"))
    codes = [str(r[0]) for r in rows if r and r[0] is not None]
    return [c for c in codes if is_a_share_code(c)]


def _query_dividend(code: str, year: int, year_type: str, retries: int = 2, retry_wait: float = 1.5) -> pd.DataFrame:
    last_exc = None
    for i in range(max(1, retries)):
        try:
            rs = bs.query_dividend_data(code=code, year=str(year), yearType=year_type)
            if rs.error_code == "10001001":
                # Session expired / not logged in; relogin and retry in-place.
                try:
                    bs.logout()
                except Exception:
                    pass
                lg = bs.login()
                if lg.error_code != "0":
                    raise RuntimeError(f"relogin failed: {lg.error_code} {lg.error_msg}")
                raise RuntimeError(f"query_dividend_data failed: {rs.error_code} {rs.error_msg}")
            if rs.error_code != "0":
                raise RuntimeError(f"query_dividend_data failed: {rs.error_code} {rs.error_msg}")
            return iter_baostock_rs(rs)
        except Exception as exc:
            last_exc = exc
            if i < retries - 1:
                time.sleep(retry_wait)
    if last_exc:
        raise last_exc
    return pd.DataFrame()


def _query_dividend_worker(
    code: str, year: int, year_type: str, retries: int, retry_wait: float
) -> pd.DataFrame:
    """Isolated process worker: login/query/logout per symbol-year task."""
    lg = bs.login()
    if lg.error_code != "0":
        raise RuntimeError(f"baostock login failed: {lg.error_code} {lg.error_msg}")
    try:
        return _query_dividend(code=code, year=year, year_type=year_type, retries=retries, retry_wait=retry_wait)
    finally:
        try:
            bs.logout()
        except Exception:
            pass


def build_dividend_events_raw(
    mode: str = "incremental",
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
    year_type: str = "operate",
    table_name: str = "dividend_events_raw",
    symbols: Optional[Sequence[str]] = None,
    max_symbols: int = 0,
    lookback_years: int = 3,
    workers: int = 1,
    query_retries: int = 2,
    retry_wait: float = 1.5,
    resume: bool = True,
    checkpoint_table: str = "dividend_events_checkpoint",
    reset_checkpoint: bool = False,
) -> Dict[str, object]:
    mode = str(mode).lower()
    if mode not in {"full", "incremental"}:
        raise ValueError("mode must be 'full' or 'incremental'")
    if year_type not in {"operate", "report"}:
        raise ValueError("year_type must be 'operate' or 'report'")

    now_year = datetime.today().year
    end_year = int(end_year or now_year)
    user_start_year = start_year
    if start_year is None:
        if mode == "full":
            start_year = DEFAULT_START_YEAR
        else:
            start_year = max(DEFAULT_START_YEAR, end_year - int(max(1, lookback_years)) + 1)
    start_year = int(start_year)
    if start_year > end_year:
        raise ValueError("start_year must be <= end_year")

    logger = init_logger("qfrf.data.dividend")
    t0 = time.time()

    stats = DividendBuildStats(
        mode=mode,
        year_type=year_type,
        start_year=start_year,
        end_year=end_year,
    )

    engine = mysql_engine()
    columns = [
        "event_id",
        "code",
        "year",
        "year_type",
        "dividPreNoticeDate",
        "dividAgmPumDate",
        "dividPlanAnnounceDate",
        "dividPlanDate",
        "dividRegistDate",
        "dividOperateDate",
        "dividPayDate",
        "dividStockMarketDate",
        "dividCashPsBeforeTax",
        "dividCashPsAfterTax",
        "dividStocksPs",
        "dividCashStock",
        "dividReserveToStockPs",
        "raw_payload",
    ]

    try:
        with engine.begin() as conn:
            _ensure_table(conn, table_name)
            _ensure_checkpoint_table(conn, checkpoint_table)
            if reset_checkpoint:
                conn.execute(
                    text(
                        f"""
                        DELETE FROM {checkpoint_table}
                        WHERE `year_type`=:year_type
                          AND `year` BETWEEN :start_year AND :end_year
                        """
                    ),
                    {"year_type": year_type, "start_year": int(start_year), "end_year": int(end_year)},
                )

        with engine.connect() as conn:
            if symbols:
                codes = sorted(set(str(s).strip() for s in symbols if str(s).strip()))
                codes = [c for c in codes if is_a_share_code(c)]
            else:
                codes = _existing_codes(conn)

            if not codes:
                # fallback to query_all_stock when daily table is empty
                codes = resolve_a_share_stock_list(end_date=datetime.today().strftime("%Y-%m-%d"))

            if max_symbols and max_symbols > 0:
                codes = codes[:max_symbols]
            stats.symbols_total = len(codes)

            task_plan: list[tuple[str, int]] = []
            for code in codes:
                code_start = start_year
                if mode == "incremental" and user_start_year is None:
                    row = conn.execute(
                        text(
                            f"""
                            SELECT MAX(`year`) FROM {table_name}
                            WHERE `code`=:code AND `year_type`=:year_type
                            """
                        ),
                        {"code": code, "year_type": year_type},
                    ).fetchone()
                    if row and row[0] is not None:
                        code_start = max(
                            start_year,
                            DEFAULT_START_YEAR,
                            int(row[0]) - int(max(1, lookback_years)) + 1,
                        )
                for y in range(int(code_start), end_year + 1):
                    task_plan.append((code, y))

            done_tasks = set()
            if resume:
                done_tasks = _load_done_tasks(
                    conn=conn,
                    checkpoint_table=checkpoint_table,
                    year_type=year_type,
                    start_year=int(start_year),
                    end_year=int(end_year),
                )
                if done_tasks:
                    before = len(task_plan)
                    task_plan = [(c, y) for (c, y) in task_plan if (c, y) not in done_tasks]
                    stats.symbol_year_skipped = before - len(task_plan)

        stats.symbol_year_tasks = len(task_plan)
        done_tasks_count = 0
        progress_t0 = time.perf_counter()

        if int(workers) > 1:
            with ProcessPoolExecutor(max_workers=int(workers)) as ex:
                fut_map = {
                    ex.submit(_query_dividend_worker, code, y, year_type, query_retries, retry_wait): (code, y)
                    for code, y in task_plan
                }
                for fut in as_completed(fut_map):
                    code, y = fut_map[fut]
                    try:
                        raw_df = fut.result()
                        norm_df = normalize_baostock_dividend_df(raw_df, code=code, year=y, year_type=year_type)

                        # Commit every symbol-year task so records are visible during a long run.
                        with engine.begin() as write_conn:
                            write_conn.execute(
                                text(
                                    f"DELETE FROM {table_name} WHERE `code`=:code AND `year`=:year AND `year_type`=:year_type"
                                ),
                                {"code": code, "year": y, "year_type": year_type},
                            )
                            written = _upsert_dataframe(write_conn, table_name=table_name, df=norm_df, columns=columns)
                            _mark_task_status(
                                conn=write_conn,
                                checkpoint_table=checkpoint_table,
                                code=code,
                                year=y,
                                year_type=year_type,
                                status="done",
                                last_error=None,
                            )
                        stats.rows_written += written
                        stats.symbol_year_updated += 1
                    except Exception as exc:
                        stats.failed_tasks += 1
                        logger.error("dividend fetch failed code=%s year=%s: %s", code, y, exc)
                        with engine.begin() as write_conn:
                            _mark_task_status(
                                conn=write_conn,
                                checkpoint_table=checkpoint_table,
                                code=code,
                                year=y,
                                year_type=year_type,
                                status="failed",
                                last_error=str(exc),
                            )
                    finally:
                        done_tasks_count += 1
                        _print_progress(
                            done=done_tasks_count,
                            total=stats.symbol_year_tasks,
                            ok=stats.symbol_year_updated,
                            failed=stats.failed_tasks,
                            elapsed_seconds=time.perf_counter() - progress_t0,
                            prefix="Loading",
                        )

                        if done_tasks_count % 500 == 0:
                            logger.info(
                                "dividend progress: tasks=%s/%s updated=%s failed=%s skipped=%s rows=%s",
                                done_tasks_count,
                                stats.symbol_year_tasks,
                                stats.symbol_year_updated,
                                stats.failed_tasks,
                                stats.symbol_year_skipped,
                                stats.rows_written,
                            )
        else:
            lg = bs.login()
            if lg.error_code != "0":
                raise RuntimeError(f"baostock login failed: {lg.error_code} {lg.error_msg}")
            try:
                for code, y in task_plan:
                    try:
                        raw_df = _query_dividend(
                            code=code,
                            year=y,
                            year_type=year_type,
                            retries=query_retries,
                            retry_wait=retry_wait,
                        )
                        norm_df = normalize_baostock_dividend_df(raw_df, code=code, year=y, year_type=year_type)

                        with engine.begin() as write_conn:
                            write_conn.execute(
                                text(
                                    f"DELETE FROM {table_name} WHERE `code`=:code AND `year`=:year AND `year_type`=:year_type"
                                ),
                                {"code": code, "year": y, "year_type": year_type},
                            )
                            written = _upsert_dataframe(write_conn, table_name=table_name, df=norm_df, columns=columns)
                            _mark_task_status(
                                conn=write_conn,
                                checkpoint_table=checkpoint_table,
                                code=code,
                                year=y,
                                year_type=year_type,
                                status="done",
                                last_error=None,
                            )
                        stats.rows_written += written
                        stats.symbol_year_updated += 1
                    except Exception as exc:
                        stats.failed_tasks += 1
                        logger.error("dividend fetch failed code=%s year=%s: %s", code, y, exc)
                        with engine.begin() as write_conn:
                            _mark_task_status(
                                conn=write_conn,
                                checkpoint_table=checkpoint_table,
                                code=code,
                                year=y,
                                year_type=year_type,
                                status="failed",
                                last_error=str(exc),
                            )
                    finally:
                        done_tasks_count += 1
                        _print_progress(
                            done=done_tasks_count,
                            total=stats.symbol_year_tasks,
                            ok=stats.symbol_year_updated,
                            failed=stats.failed_tasks,
                            elapsed_seconds=time.perf_counter() - progress_t0,
                            prefix="Loading",
                        )

                        if done_tasks_count % 500 == 0:
                            logger.info(
                                "dividend progress: tasks=%s/%s updated=%s failed=%s skipped=%s rows=%s",
                                done_tasks_count,
                                stats.symbol_year_tasks,
                                stats.symbol_year_updated,
                                stats.failed_tasks,
                                stats.symbol_year_skipped,
                                stats.rows_written,
                            )
            finally:
                try:
                    bs.logout()
                except Exception:
                    pass
    finally:
        try:
            bs.logout()
        except Exception:
            pass

    stats.elapsed_seconds = time.time() - t0
    out = stats.to_dict()
    logger.info("build_dividend_events_raw done: %s", out)
    return out


def parse_args(argv: Optional[Sequence[str]] = None):
    parser = __import__("argparse").ArgumentParser(description="Ingest Baostock dividend data into MySQL")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--start_year", type=int, default=None)
    parser.add_argument("--end_year", type=int, default=None)
    parser.add_argument("--year_type", choices=["operate", "report"], default="operate")
    parser.add_argument("--table_name", default="dividend_events_raw")
    parser.add_argument("--symbols", default=None, help="Comma-separated")
    parser.add_argument("--max_symbols", type=int, default=0)
    parser.add_argument("--lookback_years", type=int, default=3)
    parser.add_argument("--workers", type=int, default=1, help="Concurrent process workers for symbol-year fetch")
    parser.add_argument("--query_retries", type=int, default=2)
    parser.add_argument("--retry_wait", type=float, default=1.5)
    parser.add_argument("--resume", action="store_true", default=True, help="Resume from checkpoint table")
    parser.add_argument("--no_resume", action="store_true", help="Disable checkpoint resume")
    parser.add_argument("--checkpoint_table", default="dividend_events_checkpoint")
    parser.add_argument("--reset_checkpoint", action="store_true", help="Clear checkpoint rows in the selected year range")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    stats = build_dividend_events_raw(
        mode=args.mode,
        start_year=args.start_year,
        end_year=args.end_year,
        year_type=args.year_type,
        table_name=args.table_name,
        symbols=symbols,
        max_symbols=args.max_symbols,
        lookback_years=args.lookback_years,
        workers=args.workers,
        query_retries=args.query_retries,
        retry_wait=args.retry_wait,
        resume=False if args.no_resume else bool(args.resume),
        checkpoint_table=args.checkpoint_table,
        reset_checkpoint=bool(args.reset_checkpoint),
    )
    print("build_dividend_events_raw done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
