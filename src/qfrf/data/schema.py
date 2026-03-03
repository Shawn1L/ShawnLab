from __future__ import annotations

from typing import Dict

import pandas as pd

# Raw CSV column name -> standardized column name
RAW_TO_STANDARD_COLUMNS: Dict[str, str] = {
    "code": "symbol",
    "date": "date",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "preclose": "pre_close",
    "volume": "volume",
    "amount": "amount",
    "adjustflag": "adjust_flag",
    "turn": "turnover",
    "tradestatus": "trade_status",
    "pctChg": "pct_chg",
    "peTTM": "pe_ttm",
    "pbMRQ": "pb_mrq",
    "psTTM": "ps_ttm",
    "pcfNcfTTM": "pcf_ncf_ttm",
    "isST": "is_st",
}

# Use float32 for price/factor-like fields to reduce memory.
# Keep volume/amount as float64 to preserve large-value precision.
NUMERIC_DTYPES: Dict[str, str] = {
    "open": "float32",
    "high": "float32",
    "low": "float32",
    "close": "float32",
    "pre_close": "float32",
    "turnover": "float32",
    "pct_chg": "float32",
    "pe_ttm": "float32",
    "pb_mrq": "float32",
    "ps_ttm": "float32",
    "pcf_ncf_ttm": "float32",
    "adjust_flag": "float32",
    "trade_status": "float32",
    "is_st": "float32",
    "volume": "float64",
    "amount": "float64",
}


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Standardize raw daily dataframe:
    1) rename columns to canonical names
    2) convert `date` to datetime64[ns]
    3) coerce numeric columns to configured float32/float64 dtypes
    """
    out = df.copy()
    out = out.rename(columns=RAW_TO_STANDARD_COLUMNS)

    if "symbol" in out.columns:
        out["symbol"] = out["symbol"].astype(str)

    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce")

    for col, dtype in NUMERIC_DTYPES.items():
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").astype(dtype)

    return out

