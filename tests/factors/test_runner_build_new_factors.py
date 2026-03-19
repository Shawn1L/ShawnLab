from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import numpy as np
import pandas as pd

from qfrf.factors.runner import build_factors_for_date


def test_build_factors_for_date_with_new_factors(monkeypatch):
    trade_dates = pd.date_range("2025-01-01", periods=160, freq="B")
    target_date = trade_dates[-1]
    symbols = ["sh.600000", "sz.000001"]
    captured: dict[str, int] = {}
    tmp_path = Path("artifacts") / f"test_runner_{uuid.uuid4().hex}"

    def _fake_calendar(start, end):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        return [d for d in trade_dates if start_ts <= d <= end_ts]

    def _fake_universe(date, min_history=60, **kwargs):
        captured["min_history"] = int(min_history)
        return list(symbols)

    def _fake_panel(symbols, start, end, fields=None):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        used_dates = [d for d in trade_dates if start_ts <= d <= end_ts]
        rows = []
        for code, base in [("sh.600000", 10.0), ("sz.000001", 20.0)]:
            for i, d in enumerate(used_dates):
                close = base + i * 0.1
                rows.append(
                    {
                        "trade_date": d,
                        "ts_code": code,
                        "adj_close": close,
                        "adj_high": close * 1.02,
                        "adj_low": close * 0.98,
                        "volume": 1000.0 + i * 12.0,
                    }
                )
        return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    monkeypatch.setattr("qfrf.factors.runner.get_calendar", _fake_calendar)
    monkeypatch.setattr("qfrf.factors.runner.get_universe", _fake_universe)
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", _fake_panel)

    factor_names = [
        "ret_120",
        "volatility_60",
        "volume_ratio_10_60",
        "price_position_120",
        "amplitude_20",
    ]
    try:
        out = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=factor_names,
            out_dir=tmp_path,
            overwrite=True,
            mode="error",
        )

        assert captured["min_history"] == 1
        assert out["trade_date"].nunique() == 1
        assert pd.Timestamp(out["trade_date"].iloc[0]) == target_date
        for col in factor_names:
            assert col in out.columns
            assert not np.isinf(pd.to_numeric(out[col], errors="coerce")).any()

        partition = tmp_path / f"date={target_date.strftime('%Y-%m-%d')}" / "part-00000.parquet"
        assert partition.exists()
    finally:
        shutil.rmtree(tmp_path, ignore_errors=True)


def test_build_factors_with_insufficient_history_writes_nan_for_long_windows(monkeypatch):
    trade_dates = pd.date_range("2025-01-01", periods=80, freq="B")
    target_date = trade_dates[-1]
    tmp_path = Path("artifacts") / f"test_runner_short_hist_{uuid.uuid4().hex}"

    def _fake_calendar(start, end):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        return [d for d in trade_dates if start_ts <= d <= end_ts]

    def _fake_universe(date, min_history=60, **kwargs):
        return ["sh.600000", "sz.000001"]

    def _fake_panel(symbols, start, end, fields=None):
        start_ts = pd.to_datetime(start)
        end_ts = pd.to_datetime(end)
        used_dates = [d for d in trade_dates if start_ts <= d <= end_ts]
        rows = []
        for code, base in [("sh.600000", 10.0), ("sz.000001", 20.0)]:
            for i, d in enumerate(used_dates):
                close = base + i * 0.1
                rows.append(
                    {
                        "trade_date": d,
                        "ts_code": code,
                        "adj_close": close,
                        "adj_high": close * 1.02,
                        "adj_low": close * 0.98,
                        "volume": 1000.0 + i * 12.0,
                    }
                )
        return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    monkeypatch.setattr("qfrf.factors.runner.get_calendar", _fake_calendar)
    monkeypatch.setattr("qfrf.factors.runner.get_universe", _fake_universe)
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", _fake_panel)

    try:
        out = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["price_position_60", "price_position_120", "ret_120"],
            out_dir=tmp_path,
            overwrite=True,
            mode="error",
        )

        assert out["price_position_60"].notna().all()
        assert out["price_position_120"].isna().all()
        assert out["ret_120"].isna().all()
    finally:
        shutil.rmtree(tmp_path, ignore_errors=True)
