from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import pandas as pd
import pytest

from qfrf.factors.runner import build_factors_for_date


def _make_panel(trade_dates: list[pd.Timestamp], trend_scale: float = 1.0) -> pd.DataFrame:
    rows = []
    for code, base in [("sh.600000", 10.0), ("sz.000001", 20.0)]:
        for i, d in enumerate(trade_dates):
            close = base + i * 0.2 * trend_scale
            rows.append(
                {
                    "trade_date": d,
                    "ts_code": code,
                    "adj_close": close,
                    "adj_high": close * 1.02,
                    "adj_low": close * 0.98,
                    "volume": 1000.0 + i * 7.0,
                }
            )
    return pd.DataFrame(rows).sort_values(["ts_code", "trade_date"]).reset_index(drop=True)


def test_merge_existing_first_write_when_partition_missing(monkeypatch):
    trade_dates = list(pd.date_range("2025-01-01", periods=160, freq="B"))
    target_date = trade_dates[-1]
    out_dir = Path("artifacts") / f"test_merge_first_{uuid.uuid4().hex}"

    monkeypatch.setattr(
        "qfrf.factors.runner.get_calendar",
        lambda start, end: [d for d in trade_dates if pd.to_datetime(start) <= d <= pd.to_datetime(end)],
    )
    monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000", "sz.000001"])
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates))

    try:
        out = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_120"],
            out_dir=out_dir,
            overwrite=False,
            mode="error",
            merge_existing=True,
        )
        assert "ret_120" in out.columns
        partition = out_dir / f"date={target_date.strftime('%Y-%m-%d')}" / "part-00000.parquet"
        assert partition.exists()
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_merge_existing_preserves_old_columns_and_keys(monkeypatch):
    trade_dates = list(pd.date_range("2025-01-01", periods=160, freq="B"))
    target_date = trade_dates[-1]
    out_dir = Path("artifacts") / f"test_merge_preserve_{uuid.uuid4().hex}"

    monkeypatch.setattr(
        "qfrf.factors.runner.get_calendar",
        lambda start, end: [d for d in trade_dates if pd.to_datetime(start) <= d <= pd.to_datetime(end)],
    )
    monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000", "sz.000001"])
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates))

    try:
        first = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_5"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=False,
        )
        first_keys = set(zip(pd.to_datetime(first["trade_date"]), first["ts_code"].astype(str)))

        second = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_10"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=True,
        )
        second_keys = set(zip(pd.to_datetime(second["trade_date"]), second["ts_code"].astype(str)))

        assert "ret_5" in second.columns
        assert "ret_10" in second.columns
        assert len(second) == len(first)
        assert first_keys == second_keys
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_merge_existing_overwrites_same_factor_column(monkeypatch):
    trade_dates = list(pd.date_range("2025-01-01", periods=160, freq="B"))
    target_date = trade_dates[-1]
    out_dir = Path("artifacts") / f"test_merge_override_{uuid.uuid4().hex}"

    monkeypatch.setattr(
        "qfrf.factors.runner.get_calendar",
        lambda start, end: [d for d in trade_dates if pd.to_datetime(start) <= d <= pd.to_datetime(end)],
    )
    monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000", "sz.000001"])

    try:
        monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates, 1.0))
        first = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_5"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=False,
        )

        monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates, 1.8))
        second = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_5"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=True,
        )

        merged = first[["trade_date", "ts_code", "ret_5"]].merge(
            second[["trade_date", "ts_code", "ret_5"]],
            on=["trade_date", "ts_code"],
            suffixes=("_old", "_new"),
            how="inner",
        )
        assert not (merged["ret_5_old"].round(12) == merged["ret_5_new"].round(12)).all()
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_merge_existing_rejects_duplicate_keys_in_existing_partition(monkeypatch):
    trade_dates = list(pd.date_range("2025-01-01", periods=160, freq="B"))
    target_date = trade_dates[-1]
    out_dir = Path("artifacts") / f"test_merge_dup_{uuid.uuid4().hex}"
    partition = out_dir / f"date={target_date.strftime('%Y-%m-%d')}" / "part-00000.parquet"
    partition.parent.mkdir(parents=True, exist_ok=True)
    dup_df = pd.DataFrame(
        {
            "trade_date": [target_date, target_date],
            "ts_code": ["sh.600000", "sh.600000"],
            "ret_5": [0.1, 0.2],
        }
    )
    dup_df.to_parquet(partition, index=False)

    monkeypatch.setattr(
        "qfrf.factors.runner.get_calendar",
        lambda start, end: [d for d in trade_dates if pd.to_datetime(start) <= d <= pd.to_datetime(end)],
    )
    monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000", "sz.000001"])
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates))

    try:
        with pytest.raises(ValueError, match="duplicated keys"):
            build_factors_for_date(
                trade_date=target_date.strftime("%Y-%m-%d"),
                factor_names=["ret_10"],
                out_dir=out_dir,
                overwrite=True,
                mode="error",
                merge_existing=True,
            )
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_merge_existing_uses_existing_keys_not_fresh_universe(monkeypatch):
    trade_dates = list(pd.date_range("2025-01-01", periods=160, freq="B"))
    target_date = trade_dates[-1]
    out_dir = Path("artifacts") / f"test_merge_keep_keys_{uuid.uuid4().hex}"

    monkeypatch.setattr(
        "qfrf.factors.runner.get_calendar",
        lambda start, end: [d for d in trade_dates if pd.to_datetime(start) <= d <= pd.to_datetime(end)],
    )
    monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000", "sz.000001"])
    monkeypatch.setattr("qfrf.factors.runner.load_factor_panel", lambda symbols, start, end, fields=None: _make_panel(trade_dates))

    try:
        first = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_5"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=False,
        )
        assert len(first) == 2

        # Simulate fresh universe shrinking (the production failure case).
        monkeypatch.setattr("qfrf.factors.runner.get_universe", lambda date, min_history=60, **kwargs: ["sh.600000"])
        second = build_factors_for_date(
            trade_date=target_date.strftime("%Y-%m-%d"),
            factor_names=["ret_120"],
            out_dir=out_dir,
            overwrite=True,
            mode="error",
            merge_existing=True,
        )

        assert len(second) == 2
        assert {"ret_5", "ret_120"}.issubset(second.columns)
        assert set(second["ts_code"]) == {"sh.600000", "sz.000001"}
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
