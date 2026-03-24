from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import pandas as pd
import pytest

from qfrf.backtest.datafeed import BacktestDataFeed


def _write_snapshot_partition(root: Path, trade_date: str, rows: list[dict[str, object]]) -> None:
    p = root / "daily_by_date" / f"date={trade_date}" / "part-00000.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(p, index=False)


def test_get_universe_fallback_requires_mysql_for_min_history_gt_one(monkeypatch):
    tmp = Path("artifacts") / f"test_datafeed_{uuid.uuid4().hex}"
    try:
        _write_snapshot_partition(
            tmp,
            "2025-01-03",
            [
                {"date": "2025-01-03", "symbol": "a", "close": 10.0, "trade_status": 1, "is_st": 0},
            ],
        )
        monkeypatch.setattr("qfrf.backtest.datafeed.data_api.get_universe", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("db down")))
        feed = BacktestDataFeed(processed_dir=tmp)
        with pytest.raises(RuntimeError, match="min_history > 1 consistency"):
            feed.get_universe("2025-01-03", min_history=2, exclude_st=True, require_trading=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_get_universe_fallback_applies_same_day_filters_when_min_history_one(monkeypatch):
    tmp = Path("artifacts") / f"test_datafeed_{uuid.uuid4().hex}"
    try:
        _write_snapshot_partition(
            tmp,
            "2025-01-03",
            [
                {"date": "2025-01-03", "symbol": "a", "close": 10.0, "trade_status": 1, "is_st": 0},
                {"date": "2025-01-03", "symbol": "b", "close": 0.0, "trade_status": 1, "is_st": 0},
                {"date": "2025-01-03", "symbol": "c", "close": 11.0, "trade_status": 0, "is_st": 0},
                {"date": "2025-01-03", "symbol": "d", "close": 12.0, "trade_status": 1, "is_st": 1},
            ],
        )
        monkeypatch.setattr("qfrf.backtest.datafeed.data_api.get_universe", lambda **kwargs: (_ for _ in ()).throw(RuntimeError("db down")))
        feed = BacktestDataFeed(processed_dir=tmp)
        universe = feed.get_universe("2025-01-03", min_history=1, exclude_st=True, require_trading=True)
        assert universe == {"a"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
