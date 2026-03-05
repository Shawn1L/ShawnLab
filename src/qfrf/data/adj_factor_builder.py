from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from qfrf.common.config import load_configs
from qfrf.common.logging import init_logger

ADJ_TYPE_BACKWARD = "backward"  # 后复权
ADJ_TYPE_FORWARD = "forward"  # 前复权


@dataclass
class AdjBuildStats:
    mode: str
    adj_type: str
    output_table: str
    daily_table: str
    actions_table: str
    calendar_table: Optional[str]
    symbols_total: int = 0
    symbols_updated: int = 0
    rows_written: int = 0
    elapsed_seconds: float = 0.0

    def to_dict(self) -> Dict[str, object]:
        return {
            "mode": self.mode,
            "adj_type": self.adj_type,
            "output_table": self.output_table,
            "daily_table": self.daily_table,
            "actions_table": self.actions_table,
            "calendar_table": self.calendar_table,
            "symbols_total": self.symbols_total,
            "symbols_updated": self.symbols_updated,
            "rows_written": self.rows_written,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
        }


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


def _to_date_str(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    ts = pd.to_datetime(v, errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"invalid date: {v!r}")
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        text(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_name = :table_name
            """
        ),
        {"table_name": table_name},
    ).fetchone()
    return bool(row and int(row[0]) > 0)


def _table_columns(conn, table_name: str) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT COLUMN_NAME
            FROM information_schema.columns
            WHERE table_schema = DATABASE() AND table_name = :table_name
            ORDER BY ORDINAL_POSITION
            """
        ),
        {"table_name": table_name},
    ).fetchall()
    return [str(r[0]) for r in rows]


def _ensure_output_table(conn, output_table: str) -> None:
    conn.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS {output_table} (
              `date` DATE NOT NULL,
              `code` VARCHAR(16) NOT NULL,
              `adj_factor` DOUBLE NOT NULL,
              UNIQUE KEY uk_date_code (`date`,`code`),
              KEY idx_code (`code`),
              KEY idx_date (`date`)
            ) ENGINE=InnoDB
            """
        )
    )


def _resolve_actions_column(columns: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    lower_map = {c.lower(): c for c in columns}
    for cand in candidates:
        picked = lower_map.get(cand.lower())
        if picked:
            return picked
    return None


def _resolve_required_column(table_name: str, columns: Sequence[str], candidates: Sequence[str], field_name: str) -> str:
    col = _resolve_actions_column(columns, candidates)
    if not col:
        raise ValueError(f"{table_name} missing required column for {field_name}: candidates={list(candidates)}")
    return col


def normalize_actions_df(actions_df: pd.DataFrame) -> pd.DataFrame:
    if actions_df.empty:
        return pd.DataFrame(columns=["code", "ex_date", "cash_div", "stock_ratio", "rights_ratio", "rights_price"])

    cols = actions_df.columns.tolist()
    code_col = _resolve_actions_column(cols, ["code", "symbol"])
    ex_date_col = _resolve_actions_column(
        cols,
        ["ex_date", "dividOperateDate", "operate_date", "dividend_date", "date"],
    )
    if code_col is None or ex_date_col is None:
        raise ValueError("actions table must include code/symbol and ex_date/dividOperateDate columns")

    cash_col = _resolve_actions_column(
        cols,
        ["cash_dividend", "dividCashPsBeforeTax", "dividCashPsAfterTax", "cash_ps", "cash_div_ps"],
    )
    stock_bonus_col = _resolve_actions_column(
        cols,
        ["stock_dividend", "dividStocksPs", "bonus_share_ratio", "stock_bonus_ratio"],
    )
    stock_transfer_col = _resolve_actions_column(
        cols,
        ["stock_transfer", "transfer_ratio", "dividReserveToStockPs", "reserve_to_stock_ps"],
    )
    rights_ratio_col = _resolve_actions_column(
        cols,
        ["rights_ratio", "allotment_ratio", "rightsissue_ratio"],
    )
    rights_price_col = _resolve_actions_column(
        cols,
        ["rights_price", "allotment_price", "rightsissue_price"],
    )

    out = pd.DataFrame()
    out["code"] = actions_df[code_col].astype(str).str.strip()
    out["ex_date"] = pd.to_datetime(actions_df[ex_date_col], errors="coerce")

    def _to_num(series_name: Optional[str]) -> pd.Series:
        if not series_name:
            return pd.Series(0.0, index=actions_df.index)
        return pd.to_numeric(actions_df[series_name], errors="coerce").fillna(0.0)

    cash = _to_num(cash_col)
    stock_ratio = _to_num(stock_bonus_col) + _to_num(stock_transfer_col)
    rights_ratio = _to_num(rights_ratio_col)
    rights_price = _to_num(rights_price_col)

    out["cash_div"] = cash
    out["stock_ratio"] = stock_ratio
    out["rights_ratio"] = rights_ratio
    out["rights_price"] = rights_price
    out = out.dropna(subset=["ex_date"])
    out = out[out["code"] != ""]

    if out.empty:
        return pd.DataFrame(columns=["code", "ex_date", "cash_div", "stock_ratio", "rights_ratio", "rights_price"])

    out = (
        out.groupby(["code", "ex_date"], as_index=False)[["cash_div", "stock_ratio", "rights_ratio", "rights_price"]]
        .sum()
        .sort_values(["code", "ex_date"])
        .reset_index(drop=True)
    )
    return out


def compute_backward_adj_factor(
    daily_df: pd.DataFrame,
    actions_df: pd.DataFrame,
    base_factor: float = 1.0,
) -> pd.DataFrame:
    if daily_df.empty:
        return pd.DataFrame(columns=["date", "code", "adj_factor"])

    work = daily_df.copy()
    work["date"] = pd.to_datetime(work["date"], errors="coerce")
    work["preclose"] = pd.to_numeric(work["preclose"], errors="coerce")
    work = work.dropna(subset=["date"])
    work = work.sort_values("date").reset_index(drop=True)

    normalized_cols = {"code", "ex_date", "cash_div", "stock_ratio", "rights_ratio", "rights_price"}
    if normalized_cols.issubset(set(actions_df.columns)):
        events = actions_df.copy()
        events["code"] = events["code"].astype(str).str.strip()
        events["ex_date"] = pd.to_datetime(events["ex_date"], errors="coerce")
        for c in ["cash_div", "stock_ratio", "rights_ratio", "rights_price"]:
            events[c] = pd.to_numeric(events[c], errors="coerce").fillna(0.0)
        events = events.dropna(subset=["ex_date"])
    else:
        events = normalize_actions_df(actions_df)
    if events.empty:
        step = pd.Series(1.0, index=work.index)
    else:
        event_by_day = (
            events.groupby("ex_date", as_index=False)[["cash_div", "stock_ratio", "rights_ratio", "rights_price"]]
            .sum()
            .rename(columns={"ex_date": "date"})
        )
        merged = work[["date", "preclose"]].merge(event_by_day, on="date", how="left")
        merged[["cash_div", "stock_ratio", "rights_ratio", "rights_price"]] = merged[
            ["cash_div", "stock_ratio", "rights_ratio", "rights_price"]
        ].fillna(0.0)

        denominator = merged["preclose"] * (1.0 + merged["stock_ratio"] + merged["rights_ratio"])
        numerator = merged["preclose"] - merged["cash_div"] + merged["rights_ratio"] * merged["rights_price"]

        ratio = np.where((denominator > 0) & (numerator > 0), numerator / denominator, 1.0)
        step = pd.Series(np.where(ratio > 0, 1.0 / ratio, 1.0), index=work.index)

    work["adj_factor"] = float(base_factor) * step.cumprod()
    out = work[["date", "code", "adj_factor"]].copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    out = out.dropna(subset=["date"])
    return out


def compute_forward_adj_factor(daily_df: pd.DataFrame, actions_df: pd.DataFrame) -> pd.DataFrame:
    if daily_df.empty:
        return pd.DataFrame(columns=["date", "code", "adj_factor"])

    hfq = compute_backward_adj_factor(daily_df=daily_df, actions_df=actions_df, base_factor=1.0)
    if hfq.empty:
        return hfq
    anchor = float(hfq["adj_factor"].iloc[-1])
    if not np.isfinite(anchor) or anchor <= 0:
        anchor = 1.0
    hfq["adj_factor"] = hfq["adj_factor"] / anchor
    return hfq


def _upsert_adj_factor(conn, output_table: str, df: pd.DataFrame) -> int:
    if df.empty:
        return 0

    sql = text(
        f"""
        INSERT INTO {output_table} (`date`,`code`,`adj_factor`)
        VALUES (:date,:code,:adj_factor)
        ON DUPLICATE KEY UPDATE `adj_factor`=VALUES(`adj_factor`)
        """
    )
    payload = df[["date", "code", "adj_factor"]].copy()
    payload = payload.where(pd.notna(payload), None)
    records = payload.to_dict(orient="records")

    total = 0
    chunk = 2000
    for i in range(0, len(records), chunk):
        batch = records[i : i + chunk]
        conn.execute(sql, batch)
        total += len(batch)
    return total


def _select_daily_with_calendar(
    conn,
    daily_table: str,
    daily_date_col: str,
    daily_code_col: str,
    daily_preclose_col: str,
    code: str,
    start_date: str,
    end_date: str,
    calendar_table: Optional[str],
    calendar_date_col: str,
) -> pd.DataFrame:
    if calendar_table and _table_exists(conn, calendar_table):
        sql = text(
            f"""
            SELECT d.`{daily_date_col}` AS date, d.`{daily_code_col}` AS code, d.`{daily_preclose_col}` AS preclose
            FROM {daily_table} d
            INNER JOIN {calendar_table} c ON d.`{daily_date_col}` = c.`{calendar_date_col}`
            WHERE d.`{daily_code_col}`=:code AND d.`{daily_date_col}` BETWEEN :start_date AND :end_date
            ORDER BY d.`{daily_date_col}`
            """
        )
    else:
        sql = text(
            f"""
            SELECT d.`{daily_date_col}` AS date, d.`{daily_code_col}` AS code, d.`{daily_preclose_col}` AS preclose
            FROM {daily_table} d
            WHERE d.`{daily_code_col}`=:code AND d.`{daily_date_col}` BETWEEN :start_date AND :end_date
            ORDER BY d.`{daily_date_col}`
            """
        )
    return pd.read_sql_query(sql, conn, params={"code": code, "start_date": start_date, "end_date": end_date})


def _select_actions_for_code(conn, actions_table: str, code: str, start_date: str, end_date: str) -> pd.DataFrame:
    # Load columns once and select all candidate fields to keep compatibility with different schemas.
    cols = _table_columns(conn, actions_table)
    if not cols:
        return pd.DataFrame()

    select_cols = [f"`{c}`" for c in cols]
    where_parts = []
    if "code" in {c.lower() for c in cols}:
        where_parts.append("`code`=:code")
    if "symbol" in {c.lower() for c in cols}:
        where_parts.append("`symbol`=:code")
    if not where_parts:
        return pd.DataFrame()

    sql = text(f"SELECT {', '.join(select_cols)} FROM {actions_table} WHERE {' OR '.join(where_parts)}")
    df = pd.read_sql_query(sql, conn, params={"code": code})
    if df.empty:
        return df

    norm = normalize_actions_df(df)
    if norm.empty:
        return norm

    s = pd.to_datetime(start_date)
    e = pd.to_datetime(end_date)
    norm = norm[(norm["ex_date"] >= s) & (norm["ex_date"] <= e)].copy()
    return norm


def _code_date_ranges(
    conn,
    daily_table: str,
    calendar_table: Optional[str],
    daily_date_col: str,
    daily_code_col: str,
    calendar_date_col: str,
) -> pd.DataFrame:
    if calendar_table and _table_exists(conn, calendar_table):
        sql = text(
            f"""
            SELECT d.`{daily_code_col}` AS code, MIN(d.`{daily_date_col}`) AS min_date, MAX(d.`{daily_date_col}`) AS max_date
            FROM {daily_table} d
            INNER JOIN {calendar_table} c ON d.`{daily_date_col}` = c.`{calendar_date_col}`
            GROUP BY d.`{daily_code_col}`
            ORDER BY d.`{daily_code_col}`
            """
        )
    else:
        sql = text(
            f"""
            SELECT `{daily_code_col}` AS code, MIN(`{daily_date_col}`) AS min_date, MAX(`{daily_date_col}`) AS max_date
            FROM {daily_table}
            GROUP BY `{daily_code_col}`
            ORDER BY `{daily_code_col}`
            """
        )
    return pd.read_sql_query(sql, conn)


def _existing_output_max_dates(conn, output_table: str) -> Dict[str, str]:
    if not _table_exists(conn, output_table):
        return {}
    sql = text(f"SELECT `code` AS code, MAX(`date`) AS max_date FROM {output_table} GROUP BY `code`")
    df = pd.read_sql_query(sql, conn)
    if df.empty:
        return {}
    out: Dict[str, str] = {}
    for _, row in df.iterrows():
        if pd.isna(row["max_date"]):
            continue
        out[str(row["code"])] = pd.Timestamp(row["max_date"]).strftime("%Y-%m-%d")
    return out


def build_adj_factor_daily(
    mode: str = "incremental",
    adj_type: str = ADJ_TYPE_BACKWARD,
    start: Optional[str] = None,
    end: Optional[str] = None,
    daily_table: str = "daily_quotes_raw",
    actions_table: str = "dividend_events_raw",
    calendar_table: Optional[str] = "calendar",
    output_table: str = "adj_factor_daily",
    symbols: Optional[Sequence[str]] = None,
) -> Dict[str, object]:
    """
    Build adj_factor_daily(date, code, adj_factor) from daily + corporate actions.

    mode:
      - full: rebuild factors for all selected symbols
      - incremental: append/recompute only required ranges

    adj_type:
      - backward (后复权, default)
      - forward  (前复权)
    """
    mode = str(mode).lower()
    adj_type = str(adj_type).lower()
    if mode not in {"full", "incremental"}:
        raise ValueError("mode must be 'full' or 'incremental'")
    if adj_type not in {ADJ_TYPE_BACKWARD, ADJ_TYPE_FORWARD}:
        raise ValueError("adj_type must be 'backward' or 'forward'")

    start = _to_date_str(start)
    end = _to_date_str(end) or datetime.today().strftime("%Y-%m-%d")

    logger = init_logger("qfrf.data.adj_factor")
    t0 = time.time()
    stats = AdjBuildStats(
        mode=mode,
        adj_type=adj_type,
        output_table=output_table,
        daily_table=daily_table,
        actions_table=actions_table,
        calendar_table=calendar_table,
    )

    engine = _engine()
    with engine.begin() as conn:
        if not _table_exists(conn, daily_table):
            raise ValueError(f"daily table not found: {daily_table}")
        if not _table_exists(conn, actions_table):
            raise ValueError(f"actions table not found: {actions_table}")

        daily_cols = _table_columns(conn, daily_table)
        daily_date_col = _resolve_required_column(daily_table, daily_cols, ["date", "trade_date"], "date")
        daily_code_col = _resolve_required_column(daily_table, daily_cols, ["code", "symbol"], "code")
        daily_preclose_col = _resolve_required_column(daily_table, daily_cols, ["preclose", "pre_close"], "preclose")

        calendar_date_col = "date"
        if calendar_table and _table_exists(conn, calendar_table):
            cal_cols = _table_columns(conn, calendar_table)
            calendar_date_col = _resolve_required_column(calendar_table, cal_cols, ["date", "trade_date"], "date")

        _ensure_output_table(conn, output_table)

        ranges = _code_date_ranges(
            conn=conn,
            daily_table=daily_table,
            calendar_table=calendar_table,
            daily_date_col=daily_date_col,
            daily_code_col=daily_code_col,
            calendar_date_col=calendar_date_col,
        )
        if ranges.empty:
            return stats.to_dict()

        ranges["min_date"] = pd.to_datetime(ranges["min_date"], errors="coerce")
        ranges["max_date"] = pd.to_datetime(ranges["max_date"], errors="coerce")
        ranges = ranges.dropna(subset=["min_date", "max_date"]).copy()
        ranges["min_date"] = ranges["min_date"].dt.strftime("%Y-%m-%d")
        ranges["max_date"] = ranges["max_date"].dt.strftime("%Y-%m-%d")
        if start:
            ranges = ranges[ranges["max_date"] >= start]

        if symbols:
            wanted = {str(s).strip() for s in symbols if str(s).strip()}
            ranges = ranges[ranges["code"].astype(str).isin(wanted)]

        existing_max = _existing_output_max_dates(conn, output_table)

        plans: list[dict[str, object]] = []
        for _, row in ranges.iterrows():
            code = str(row["code"])
            code_min = str(row["min_date"])
            code_max = min(str(row["max_date"]), end)

            if start:
                code_min = max(code_min, start)
            if code_min > code_max:
                continue

            if mode == "full" or adj_type == ADJ_TYPE_FORWARD:
                # 前复权以最新日为锚，新增数据会改变历史因子；增量模式下按全量重算该标的。
                plans.append({"code": code, "calc_start": code_min, "calc_end": code_max, "base": 1.0, "full": True})
                continue

            out_max = existing_max.get(code)
            if out_max is None:
                plans.append({"code": code, "calc_start": code_min, "calc_end": code_max, "base": 1.0, "full": False})
                continue

            if out_max >= code_max:
                continue

            base_row = conn.execute(
                text(f"SELECT `adj_factor` FROM {output_table} WHERE `code`=:code AND `date`=:d LIMIT 1"),
                {"code": code, "d": out_max},
            ).fetchone()
            base = float(base_row[0]) if base_row and base_row[0] is not None else 1.0

            inc_start = (pd.Timestamp(out_max) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            calc_start = max(code_min, inc_start)
            if calc_start <= code_max:
                plans.append({"code": code, "calc_start": calc_start, "calc_end": code_max, "base": base, "full": False})

        stats.symbols_total = len(plans)

        for idx, plan in enumerate(plans, start=1):
            code = str(plan["code"])
            calc_start = str(plan["calc_start"])
            calc_end = str(plan["calc_end"])
            base = float(plan["base"])
            full = bool(plan["full"])

            if full:
                d0 = str(ranges.loc[ranges["code"] == code, "min_date"].iloc[0])
                d1 = str(ranges.loc[ranges["code"] == code, "max_date"].iloc[0])
            else:
                d0 = calc_start
                d1 = calc_end

            daily_df = _select_daily_with_calendar(
                conn=conn,
                daily_table=daily_table,
                daily_date_col=daily_date_col,
                daily_code_col=daily_code_col,
                daily_preclose_col=daily_preclose_col,
                code=code,
                start_date=d0,
                end_date=d1,
                calendar_table=calendar_table,
                calendar_date_col=calendar_date_col,
            )
            if daily_df.empty:
                continue

            actions_df = _select_actions_for_code(
                conn=conn,
                actions_table=actions_table,
                code=code,
                start_date=d0,
                end_date=d1,
            )

            if adj_type == ADJ_TYPE_BACKWARD:
                out_df = compute_backward_adj_factor(daily_df=daily_df, actions_df=actions_df, base_factor=base)
            else:
                out_df = compute_forward_adj_factor(daily_df=daily_df, actions_df=actions_df)

            if not full and not out_df.empty:
                out_df = out_df[out_df["date"] >= calc_start]

            written = _upsert_adj_factor(conn, output_table=output_table, df=out_df)
            if written > 0:
                stats.symbols_updated += 1
                stats.rows_written += written

            if idx % 200 == 0:
                logger.info("adj factor progress: %s/%s symbols, rows_written=%s", idx, len(plans), stats.rows_written)

    stats.elapsed_seconds = time.time() - t0
    out = stats.to_dict()
    logger.info("build_adj_factor_daily done: %s", out)
    return out


def parse_args(argv: Optional[Sequence[str]] = None):
    parser = __import__("argparse").ArgumentParser(description="Build adj_factor_daily from daily + corporate actions")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--adj_type", choices=[ADJ_TYPE_BACKWARD, ADJ_TYPE_FORWARD], default=ADJ_TYPE_BACKWARD)
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD, default today")
    parser.add_argument("--daily_table", default="daily_quotes_raw")
    parser.add_argument("--actions_table", default="dividend_events_raw")
    parser.add_argument("--calendar_table", default="calendar")
    parser.add_argument("--output_table", default="adj_factor_daily")
    parser.add_argument("--symbols", default=None, help="Comma separated")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    calendar_table = args.calendar_table if args.calendar_table else None

    stats = build_adj_factor_daily(
        mode=args.mode,
        adj_type=args.adj_type,
        start=args.start,
        end=args.end,
        daily_table=args.daily_table,
        actions_table=args.actions_table,
        calendar_table=calendar_table,
        output_table=args.output_table,
        symbols=symbols,
    )

    print("build_adj_factor_daily done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
