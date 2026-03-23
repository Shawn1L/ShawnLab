from __future__ import annotations

from pathlib import Path

import pandas as pd

from qfrf.backtest.engine import BacktestConfig, BacktestEngine
from qfrf.backtest.strategy import TopKFactorStrategy


class _FakeDataFeed:
    def __init__(self):
        self.dates = ["2025-01-02", "2025-01-03", "2025-01-06"]

    def get_trading_dates(self, start: str, end: str) -> list[str]:
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        return [d for d in self.dates if start_ts <= pd.Timestamp(d) <= end_ts]

    def get_snapshot(self, trade_date: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "trade_date": [trade_date, trade_date],
                "ts_code": ["a", "b"],
                "open": [10.0, 20.0],
                "close": [10.0, 20.0],
                "trade_status": [1, 1],
                "is_st": [0, 0],
            }
        )

    def get_factor_snapshot(self, trade_date: str, factor_name: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "trade_date": [trade_date, trade_date],
                "ts_code": ["a", "b"],
                "score": [2.0, 1.0],
            }
        )

    def get_benchmark_returns(self, start: str, end: str, benchmark: str | None) -> pd.DataFrame:
        return pd.DataFrame(columns=["trade_date", "benchmark_return"])


def test_engine_event_flow_generates_trades():
    datafeed = _FakeDataFeed()
    strategy = TopKFactorStrategy(factor_name="x", k=1, rebalance_freq="daily", ascending=False)
    out_dir = "artifacts/test_engine_event_flow"
    cfg = BacktestConfig(
        start="2025-01-02",
        end="2025-01-06",
        out_dir=out_dir,
        initial_cash=1000.0,
        min_history=1,
        max_position_weight=0.5,
    )
    engine = BacktestEngine(datafeed=datafeed, strategy=strategy, config=cfg)
    summary = engine.run()
    assert int(summary["trade_count"]) > 0
    assert float(summary["max_position_weight"]) == 0.5
    assert pd.notna(pd.to_datetime(summary["start"], errors="coerce"))
    assert pd.notna(pd.to_datetime(summary["end"], errors="coerce"))
    assert (Path(out_dir) / "done.marker").exists()


class _MinHistoryEdgeDataFeed:
    def __init__(self):
        self.dates = ["2025-01-01", "2025-01-02", "2025-01-03"]

    def get_trading_dates(self, start: str, end: str) -> list[str]:
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        return [d for d in self.dates if start_ts <= pd.Timestamp(d) <= end_ts]

    def get_snapshot(self, trade_date: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "trade_date": [trade_date],
                "ts_code": ["a"],
                "open": [10.0],
                "close": [10.0],
                "trade_status": [1],
                "is_st": [0],
            }
        )

    def get_factor_snapshot(self, trade_date: str, factor_name: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "trade_date": [trade_date],
                "ts_code": ["a"],
                "score": [1.0],
            }
        )

    def get_benchmark_returns(self, start: str, end: str, benchmark: str | None) -> pd.DataFrame:
        return pd.DataFrame(columns=["trade_date", "benchmark_return"])


def test_engine_does_not_double_count_start_date_in_min_history():
    datafeed = _MinHistoryEdgeDataFeed()
    strategy = TopKFactorStrategy(factor_name="x", k=1, rebalance_freq="daily", ascending=False)
    out_dir = "artifacts/test_engine_min_history_edge"
    cfg = BacktestConfig(
        start="2025-01-02",
        end="2025-01-03",
        out_dir=out_dir,
        initial_cash=1000.0,
        min_history=3,
        max_position_weight=1.0,
    )
    engine = BacktestEngine(datafeed=datafeed, strategy=strategy, config=cfg)
    summary = engine.run()
    assert int(summary["trade_count"]) == 0


class _RebalanceTimingDataFeed:
    def __init__(self):
        self.dates = ["2025-01-02", "2025-01-03", "2025-01-06"]

    def get_trading_dates(self, start: str, end: str) -> list[str]:
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)
        return [d for d in self.dates if start_ts <= pd.Timestamp(d) <= end_ts]

    def get_snapshot(self, trade_date: str) -> pd.DataFrame:
        close_map = {
            "2025-01-02": 10.0,
            "2025-01-03": 11.0,
            "2025-01-06": 12.0,
        }
        close = float(close_map[str(trade_date)])
        return pd.DataFrame(
            {
                "trade_date": [trade_date],
                "ts_code": ["a"],
                "open": [10.0],
                "close": [close],
                "trade_status": [1],
                "is_st": [0],
            }
        )

    def get_factor_snapshot(self, trade_date: str, factor_name: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "trade_date": [trade_date],
                "ts_code": ["a"],
                "score": [1.0],
            }
        )

    def get_benchmark_returns(self, start: str, end: str, benchmark: str | None) -> pd.DataFrame:
        return pd.DataFrame(columns=["trade_date", "benchmark_return"])


def test_engine_records_eod_after_same_day_fills():
    datafeed = _RebalanceTimingDataFeed()
    strategy = TopKFactorStrategy(factor_name="x", k=1, rebalance_freq="daily", ascending=False)
    out_dir = "artifacts/test_engine_rebalance_timing"
    cfg = BacktestConfig(
        start="2025-01-02",
        end="2025-01-06",
        out_dir=out_dir,
        initial_cash=1000.0,
        min_history=1,
        max_position_weight=1.0,
        commission_rate=0.0,
        stamp_tax_rate=0.0,
        slippage_bps=0.0,
    )
    engine = BacktestEngine(datafeed=datafeed, strategy=strategy, config=cfg)
    engine.run()

    equity = pd.read_parquet(Path(out_dir) / "equity_curve.parquet")
    positions = pd.read_parquet(Path(out_dir) / "positions.parquet")
    d = "2025-01-03"
    day_equity = equity.loc[equity["trade_date"].astype(str) == d, "equity"].iloc[0]
    day_position = positions.loc[positions["trade_date"].astype(str) == d, "quantity"].sum()
    assert float(day_equity) == 1100.0
    assert int(day_position) == 100
