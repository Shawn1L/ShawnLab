from __future__ import annotations

from typing import Iterable, Sequence

import pandas as pd

from qfrf.data.api import load_adj_factor, load_daily

KEY_COLUMNS = ["trade_date", "ts_code"]
BASE_COLUMNS = [
    "open",
    "high",
    "low",
    "close",
    "preclose",
    "volume",
    "amount",
    "adj_factor",
]
ADJ_PRICE_COLUMNS = ["adj_open", "adj_high", "adj_low", "adj_close"]


def _normalize_daily_df(daily_df: pd.DataFrame) -> pd.DataFrame:
    if daily_df.empty:
        return pd.DataFrame(columns=KEY_COLUMNS + BASE_COLUMNS)

    out = daily_df.rename(
        columns={
            "date": "trade_date",
            "symbol": "ts_code",
            "pre_close": "preclose",
        }
    ).copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out["ts_code"] = out["ts_code"].astype(str)
    for col in ["open", "high", "low", "close", "preclose", "volume", "amount"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.dropna(subset=KEY_COLUMNS)
    out = out.drop_duplicates(subset=KEY_COLUMNS, keep="last")
    return out


def _normalize_adj_df(adj_df: pd.DataFrame) -> pd.DataFrame:
    if adj_df.empty:
        return pd.DataFrame(columns=KEY_COLUMNS + ["adj_factor"])
    out = adj_df.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out["ts_code"] = out["ts_code"].astype(str)
    out["adj_factor"] = pd.to_numeric(out["adj_factor"], errors="coerce")
    out = out.dropna(subset=KEY_COLUMNS)
    out = out.drop_duplicates(subset=KEY_COLUMNS, keep="last")
    return out


def _select_columns(df: pd.DataFrame, fields: Sequence[str] | None) -> pd.DataFrame:
    if fields is None:
        selected = KEY_COLUMNS + BASE_COLUMNS + ADJ_PRICE_COLUMNS
        return df[selected]

    wanted = KEY_COLUMNS + [str(f) for f in fields if str(f)]
    selected = [c for c in wanted if c in df.columns]
    return df[selected]


def summarize_panel_quality(panel_df: pd.DataFrame) -> dict[str, object]:
    """
    Build structured quality stats for merged factor panel.
    """
    report: dict[str, object] = {
        "rows": int(len(panel_df)),
        "duplicate_keys": int(panel_df.duplicated(subset=KEY_COLUMNS).sum()),
        "missing_ratio": {},
    }
    if panel_df.empty:
        return report

    target_cols = [c for c in (BASE_COLUMNS + ADJ_PRICE_COLUMNS) if c in panel_df.columns]
    report["missing_ratio"] = {
        c: float(pd.to_numeric(panel_df[c], errors="coerce").isna().mean()) if c not in {"ts_code"} else float(panel_df[c].isna().mean())
        for c in target_cols
    }
    return report


def load_factor_panel(
    symbols: Iterable[str] | None,
    start: str,
    end: str,
    fields: Sequence[str] | None = None,
) -> pd.DataFrame:
    """
    Build canonical factor panel from daily quotes and adj factors.
    """
    symbols_list = [str(s) for s in symbols] if symbols else []
    daily_fields = ["open", "high", "low", "close", "pre_close", "volume", "amount"]
    daily_df = load_daily(symbols=symbols_list, start=start, end=end, fields=daily_fields)
    adj_df = load_adj_factor(symbols=symbols_list, start=start, end=end)

    daily_df = _normalize_daily_df(daily_df)
    adj_df = _normalize_adj_df(adj_df)
    panel = daily_df.merge(adj_df, on=KEY_COLUMNS, how="left")

    # Capture merge quality stats before filling adj_factor defaults.
    panel_quality = summarize_panel_quality(panel)

    panel["adj_factor"] = panel["adj_factor"].fillna(1.0)
    panel["adj_open"] = panel["open"] * panel["adj_factor"]
    panel["adj_high"] = panel["high"] * panel["adj_factor"]
    panel["adj_low"] = panel["low"] * panel["adj_factor"]
    panel["adj_close"] = panel["close"] * panel["adj_factor"]

    panel = panel.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
    dup_count = int(panel.duplicated(subset=KEY_COLUMNS).sum())
    if dup_count > 0:
        raise ValueError(f"Factor panel has duplicated keys: {dup_count}")
    panel_quality["duplicate_keys"] = dup_count

    selected = _select_columns(panel, fields)
    selected.attrs["quality_report"] = panel_quality
    return selected
