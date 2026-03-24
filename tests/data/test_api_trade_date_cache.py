from __future__ import annotations

import pandas as pd

import qfrf.data.api as api


class _DummyConnCtx:
    def __enter__(self):
        return object()

    def __exit__(self, exc_type, exc, tb):
        return False


class _DummyEngine:
    def connect(self):
        return _DummyConnCtx()


def test_resolve_trade_date_reuses_cached_common_calendar(monkeypatch):
    calls = {"n": 0}

    def _fake_common_calendar_df(_conn):
        calls["n"] += 1
        return pd.DataFrame({"date": ["2025-01-02", "2025-01-03", "2025-01-06"]})

    api._common_calendar_index_cached.cache_clear()
    monkeypatch.setattr(api, "_engine", lambda: _DummyEngine())
    monkeypatch.setattr(api, "_common_calendar_df", _fake_common_calendar_df)

    try:
        assert api._resolve_trade_date(None, "2025-01-03", mode="error") == "2025-01-03"
        assert api._resolve_trade_date(None, "2025-01-04", mode="previous") == "2025-01-03"
        assert calls["n"] == 1
    finally:
        api._common_calendar_index_cached.cache_clear()
