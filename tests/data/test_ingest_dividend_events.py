from __future__ import annotations

import pandas as pd

from qfrf.data.ingest_dividend_events_to_mysql import normalize_baostock_dividend_df


def test_normalize_baostock_dividend_df_basic_mapping():
    raw = pd.DataFrame(
        {
            "code": ["sh.600000", "sh.600000"],
            "dividOperateDate": ["2024-06-21", "2024-06-21"],
            "dividPlanPubDate": ["2024-05-01", "2024-05-01"],
            "dividCashPsBeforeTax": [0.12, 0.12],
            "dividStocksPs": [0.2, 0.2],
            "dividReserveToStockPs": [0.1, 0.1],
        }
    )

    out = normalize_baostock_dividend_df(raw, code="sh.600000", year=2024, year_type="operate")
    assert len(out) == 1
    row = out.iloc[0]
    assert row["code"] == "sh.600000"
    assert int(row["year"]) == 2024
    assert row["year_type"] == "operate"
    assert row["dividOperateDate"] == "2024-06-21"
    assert row["dividPlanDate"] == "2024-05-01"
    assert float(row["dividCashPsBeforeTax"]) == 0.12
    assert float(row["dividStocksPs"]) == 0.2
    assert float(row["dividReserveToStockPs"]) == 0.1
    assert isinstance(row["event_id"], str) and len(row["event_id"]) == 32


def test_normalize_baostock_dividend_df_alt_columns():
    raw = pd.DataFrame(
        {
            "operateDate": ["2023-07-10"],
            "cash_dividend": [0.3],
            "stock_dividend": [0.15],
            "stock_transfer": [0.05],
        }
    )
    out = normalize_baostock_dividend_df(raw, code="sz.000001", year=2023, year_type="operate")
    assert len(out) == 1
    row = out.iloc[0]
    assert row["dividOperateDate"] == "2023-07-10"
    assert float(row["dividCashPsBeforeTax"]) == 0.3
    assert float(row["dividStocksPs"]) == 0.15
    assert float(row["dividReserveToStockPs"]) == 0.05
