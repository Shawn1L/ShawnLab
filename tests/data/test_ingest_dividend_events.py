from __future__ import annotations

import pandas as pd

from qfrf.data.ingest_dividend_events_to_mysql import build_dividend_events_raw, normalize_baostock_dividend_df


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


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _FakeConn:
    def execute(self, stmt, params=None):
        sql = str(stmt)
        if "SELECT MAX(`year`)" in sql:
            return _FakeResult([(2025,)])
        if "DELETE FROM" in sql:
            return _FakeResult([])
        raise AssertionError(f"unexpected SQL: {sql}")


class _FakeCtx:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeEngine:
    def __init__(self):
        self.conn = _FakeConn()

    def begin(self):
        return _FakeCtx(self.conn)

    def connect(self):
        return _FakeCtx(self.conn)


def test_incremental_auto_window_does_not_backfill_before_global_start(monkeypatch):
    years_called = []

    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql.mysql_engine", lambda: _FakeEngine())
    monkeypatch.setattr(
        "qfrf.data.ingest_dividend_events_to_mysql.init_logger",
        lambda *_: type("L", (), {"info": lambda *a, **k: None, "error": lambda *a, **k: None})(),
    )
    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql._ensure_table", lambda *a, **k: None)
    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql._ensure_checkpoint_table", lambda *a, **k: None)
    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql._mark_task_status", lambda *a, **k: None)
    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql._upsert_dataframe", lambda *a, **k: 0)
    monkeypatch.setattr(
        "qfrf.data.ingest_dividend_events_to_mysql.bs.login",
        lambda: type("R", (), {"error_code": "0", "error_msg": ""})(),
    )
    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql.bs.logout", lambda: None)

    def _fake_query_dividend(code, year, year_type, retries=2, retry_wait=1.5):
        years_called.append(year)
        return pd.DataFrame()

    monkeypatch.setattr("qfrf.data.ingest_dividend_events_to_mysql._query_dividend", _fake_query_dividend)

    stats = build_dividend_events_raw(
        mode="incremental",
        start_year=None,
        end_year=2026,
        year_type="operate",
        symbols=["sh.600000"],
        lookback_years=3,
        workers=1,
        resume=False,
    )

    assert years_called == [2024, 2025, 2026]
    assert stats["start_year"] == 2024
    assert stats["symbol_year_tasks"] == 3
