from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

import baostock as bs
import pandas as pd


def iter_baostock_rs(rs) -> pd.DataFrame:
    rows: List[List[str]] = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    return pd.DataFrame(rows, columns=rs.fields)


def is_a_share_code(code: str) -> bool:
    c = str(code).strip().lower()
    return (
        c.startswith("sh.600")
        or c.startswith("sh.601")
        or c.startswith("sh.603")
        or c.startswith("sh.605")
        or c.startswith("sh.688")
        or c.startswith("sz.000")
        or c.startswith("sz.001")
        or c.startswith("sz.002")
        or c.startswith("sz.003")
        or c.startswith("sz.300")
    )


def resolve_a_share_stock_list(end_date: str, fallback_days: int = 10) -> List[str]:
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    for i in range(fallback_days):
        probe = (end_dt - timedelta(days=i)).strftime("%Y-%m-%d")
        rs = bs.query_all_stock(probe)
        if rs.error_code != "0":
            continue
        df = iter_baostock_rs(rs)
        if df.empty or "code" not in df.columns:
            continue
        codes = [c for c in df["code"].astype(str).tolist() if is_a_share_code(c)]
        if codes:
            return sorted(set(codes))
    return []
