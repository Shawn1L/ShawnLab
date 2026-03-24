from __future__ import annotations

from functools import lru_cache
from typing import Dict, List, Sequence

import pandas as pd
from sqlalchemy import text

from qfrf.common.mysql import mysql_engine


@lru_cache(maxsize=1)
def _engine():
    try:
        import pymysql  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "MySQL backend requires `pymysql`. Install it with: pip install pymysql"
        ) from exc

    return mysql_engine()


def _to_date_str(value) -> str:
    date_ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(date_ts):
        raise ValueError(f"Invalid date: {value!r}")
    return pd.Timestamp(date_ts).strftime("%Y-%m-%d")


def _calendar_codes(conn) -> str:
    code_300 = conn.execute(
        text("SELECT COUNT(*) FROM benchmarks_raw WHERE code='sh.000300'")
    ).scalar_one()
    if int(code_300) > 0:
        return "sh.000300"

    code_001 = conn.execute(
        text("SELECT COUNT(*) FROM benchmarks_raw WHERE code='sh.000001'")
    ).scalar_one()
    if int(code_001) > 0:
        return "sh.000001"

    row = conn.execute(text("SELECT code FROM benchmarks_raw LIMIT 1")).fetchone()
    if row is None:
        raise ValueError("benchmarks_raw is empty, calendar unavailable")
    return str(row[0])


def _common_calendar_df(conn) -> pd.DataFrame:
    benchmark_code = _calendar_codes(conn)
    sql = text(
        """
        SELECT b.date
        FROM (
            SELECT DISTINCT date
            FROM benchmarks_raw
            WHERE code = :benchmark_code
        ) b
        INNER JOIN (
            SELECT DISTINCT date
            FROM daily_quotes_raw
        ) d ON b.date = d.date
        ORDER BY b.date
        """
    )
    return pd.read_sql_query(sql, conn, params={"benchmark_code": benchmark_code})


@lru_cache(maxsize=1)
def _common_calendar_index_cached() -> pd.DatetimeIndex:
    with _engine().connect() as conn:
        calendar = _common_calendar_df(conn)
    if calendar.empty:
        raise ValueError("Common calendar is empty")
    cal_dates = pd.to_datetime(calendar["date"], errors="coerce").dropna()
    if cal_dates.empty:
        raise ValueError("Common calendar has no valid date")
    return pd.DatetimeIndex(cal_dates).sort_values().unique()


def _resolve_trade_date(_conn, date, mode: str) -> str:
    date_str = _to_date_str(date)
    if mode == "assume_trading":
        return date_str
    cal_dates = _common_calendar_index_cached()

    date_ts = pd.to_datetime(date_str)
    pos = int(cal_dates.searchsorted(date_ts, side="left"))
    if 0 <= pos < len(cal_dates) and pd.Timestamp(cal_dates[pos]) == pd.Timestamp(date_ts):
        return date_str

    if mode == "previous":
        prev_pos = int(cal_dates.searchsorted(date_ts, side="right")) - 1
        if prev_pos < 0:
            raise ValueError(f"Date before first trading day: {date_str}")
        return pd.Timestamp(cal_dates[prev_pos]).strftime("%Y-%m-%d")

    raise ValueError(f"Non-trading date: {date_str}")


def get_calendar(start, end) -> List[pd.Timestamp]:
    """Return common trading calendar (benchmark intersect stock dates) within [start, end]."""
    start_str = _to_date_str(start)
    end_str = _to_date_str(end)

    with _engine().connect() as conn:
        benchmark_code = _calendar_codes(conn)
        sql = text(
            """
            SELECT b.date
            FROM (
                SELECT DISTINCT date
                FROM benchmarks_raw
                WHERE code = :benchmark_code
            ) b
            INNER JOIN (
                SELECT DISTINCT date
                FROM daily_quotes_raw
            ) d ON b.date = d.date
            WHERE b.date BETWEEN :start_date AND :end_date
            ORDER BY b.date
            """
        )
        df = pd.read_sql_query(
            sql,
            conn,
            params={"benchmark_code": benchmark_code, "start_date": start_str, "end_date": end_str},
        )

    if df.empty:
        return []
    return pd.to_datetime(df["date"], errors="coerce").dropna().tolist()


def get_universe(date, min_history=60, exclude_st=True, require_trading=True, mode: str = "error") -> List[str]:
    """Return tradable symbols for one trade date using MySQL source tables."""
    with _engine().connect() as conn:
        target_date = _resolve_trade_date(conn, date, mode=mode)
        sql = text(
            """
            WITH eligible AS (
                SELECT code
                FROM daily_quotes_raw
                WHERE date <= :target_date
                GROUP BY code
                HAVING COUNT(*) >= :min_history
            ),
            today AS (
                SELECT DISTINCT code
                FROM daily_quotes_raw
                WHERE date = :target_date
                  AND (:require_trading = 0 OR tradestatus = 1)
                  AND (:exclude_st = 0 OR isST = 0)
                  AND volume > 0
                  AND close > 0
            )
            SELECT t.code AS symbol
            FROM today t
            INNER JOIN eligible e ON t.code = e.code
            ORDER BY t.code
            """
        )
        df = pd.read_sql_query(
            sql,
            conn,
            params={
                "target_date": target_date,
                "min_history": int(min_history),
                "require_trading": 1 if bool(require_trading) else 0,
                "exclude_st": 1 if bool(exclude_st) else 0,
            },
        )

    if df.empty:
        return []
    return df["symbol"].astype(str).dropna().tolist()


def get_universe_by_dates(
    dates: Sequence[str],
    min_history: int = 60,
    exclude_st: bool = True,
    require_trading: bool = True,
) -> Dict[str, List[str]]:
    """
    Batch universe query for a list of trading dates.
    Uses one SQL with window history count; falls back handled by caller if needed.
    """
    if not dates:
        return {}

    norm_dates = sorted({_to_date_str(d) for d in dates})
    min_date = norm_dates[0]
    max_date = norm_dates[-1]
    out: Dict[str, List[str]] = {d: [] for d in norm_dates}

    with _engine().connect() as conn:
        placeholders = []
        params = {
            "min_date": min_date,
            "max_date": max_date,
            "min_history": int(min_history),
            "require_trading": 1 if bool(require_trading) else 0,
            "exclude_st": 1 if bool(exclude_st) else 0,
        }
        for i, d in enumerate(norm_dates):
            k = f"d_{i}"
            params[k] = d
            placeholders.append(f":{k}")

        sql = text(
            f"""
            WITH hist AS (
                SELECT
                    `date`,
                    `code`,
                    `tradestatus`,
                    `isST`,
                    `volume`,
                    `close`,
                    COUNT(*) OVER (
                        PARTITION BY `code`
                        ORDER BY `date`
                        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                    ) AS hist_n
                FROM daily_quotes_raw
                WHERE `date` <= :max_date
            )
            SELECT `date` AS trade_date, `code` AS symbol
            FROM hist
            WHERE `date` BETWEEN :min_date AND :max_date
              AND `date` IN ({", ".join(placeholders)})
              AND hist_n >= :min_history
              AND (:require_trading = 0 OR tradestatus = 1)
              AND (:exclude_st = 0 OR isST = 0)
              AND volume > 0
              AND close > 0
            ORDER BY `date`, `code`
            """
        )
        df = pd.read_sql_query(sql, conn, params=params)

    if df.empty:
        return out
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["symbol"] = df["symbol"].astype(str)
    for d, g in df.groupby("trade_date", sort=False):
        out[str(d)] = g["symbol"].tolist()
    return out


def load_daily(symbols, start, end, fields=None) -> pd.DataFrame:
    """
    Load daily data from MySQL within [start, end].
    Output columns use normalized names and are unique on (date, symbol).
    """
    start_str = _to_date_str(start)
    end_str = _to_date_str(end)

    all_columns = [
        "date",
        "symbol",
        "open",
        "high",
        "low",
        "close",
        "pre_close",
        "volume",
        "amount",
        "adjust_flag",
        "turnover",
        "trade_status",
        "pct_chg",
        "pe_ttm",
        "pb_mrq",
        "ps_ttm",
        "pcf_ncf_ttm",
        "is_st",
    ]
    if fields:
        wanted = {"date", "symbol"} | {str(f) for f in fields}
        selected_columns = [c for c in all_columns if c in wanted]
    else:
        selected_columns = all_columns

    expr_map = {
        "date": "`date` AS date",
        "symbol": "`code` AS symbol",
        "open": "`open` AS open",
        "high": "`high` AS high",
        "low": "`low` AS low",
        "close": "`close` AS close",
        "pre_close": "`preclose` AS pre_close",
        "volume": "`volume` AS volume",
        "amount": "`amount` AS amount",
        "adjust_flag": "`adjustflag` AS adjust_flag",
        "turnover": "`turn` AS turnover",
        "trade_status": "`tradestatus` AS trade_status",
        "pct_chg": "`pctChg` AS pct_chg",
        "pe_ttm": "`peTTM` AS pe_ttm",
        "pb_mrq": "`pbMRQ` AS pb_mrq",
        "ps_ttm": "`psTTM` AS ps_ttm",
        "pcf_ncf_ttm": "`pcfNcfTTM` AS pcf_ncf_ttm",
        "is_st": "`isST` AS is_st",
    }
    select_sql = ", ".join(expr_map[c] for c in selected_columns)

    params = {"start_date": start_str, "end_date": end_str}
    where_sql = "WHERE `date` BETWEEN :start_date AND :end_date"
    if symbols:
        placeholders = []
        for i, sym in enumerate(symbols):
            key = f"sym_{i}"
            params[key] = str(sym)
            placeholders.append(f":{key}")
        if placeholders:
            where_sql += f" AND `code` IN ({', '.join(placeholders)})"

    sql = text(
        f"""
        SELECT {select_sql}
        FROM daily_quotes_raw
        {where_sql}
        ORDER BY `date`, `code`
        """
    )

    with _engine().connect() as conn:
        df = pd.read_sql_query(sql, conn, params=params)

    if df.empty:
        return pd.DataFrame(columns=selected_columns)

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.drop_duplicates(subset=["date", "symbol"], keep="last")
    df = df.sort_values(["date", "symbol"]).reset_index(drop=True)
    return df[selected_columns]


def load_adj_factor(symbols, start, end) -> pd.DataFrame:
    """
    Load adj_factor from MySQL within [start, end].
    Output columns are normalized to: trade_date, ts_code, adj_factor.
    """
    start_str = _to_date_str(start)
    end_str = _to_date_str(end)

    params = {"start_date": start_str, "end_date": end_str}
    where_sql = "WHERE `date` BETWEEN :start_date AND :end_date"
    if symbols:
        placeholders = []
        for i, sym in enumerate(symbols):
            key = f"sym_{i}"
            params[key] = str(sym)
            placeholders.append(f":{key}")
        if placeholders:
            where_sql += f" AND `code` IN ({', '.join(placeholders)})"

    sql = text(
        f"""
        SELECT
            `date` AS trade_date,
            `code` AS ts_code,
            `adj_factor` AS adj_factor
        FROM adj_factor_daily
        {where_sql}
        ORDER BY `date`, `code`
        """
    )

    with _engine().connect() as conn:
        df = pd.read_sql_query(sql, conn, params=params)

    if df.empty:
        return pd.DataFrame(columns=["trade_date", "ts_code", "adj_factor"])

    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce")
    df["ts_code"] = df["ts_code"].astype(str)
    df["adj_factor"] = pd.to_numeric(df["adj_factor"], errors="coerce")
    df = df.dropna(subset=["trade_date", "ts_code"])
    df = df.drop_duplicates(subset=["trade_date", "ts_code"], keep="last")
    df = df.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
    return df[["trade_date", "ts_code", "adj_factor"]]
