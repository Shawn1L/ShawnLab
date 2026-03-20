from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pandas as pd

from qfrf.panel.backtest import build_backtest_option_label, build_backtest_table, build_equity_compare_wide


def test_build_backtest_table_and_option_label():
    rows = [
        {
            "factor_name": "ret_20",
            "start": "2025-01-01",
            "end": "2025-01-31",
            "k": 20,
            "rebalance_freq": "weekly",
            "summary_path": "/tmp/a/summary.json",
            "generated_at": "2026-03-20T10:00:00Z",
            "total_return": 0.1,
        }
    ]
    df = build_backtest_table(rows)
    assert len(df) == 1
    assert df.iloc[0]["factor_name"] == "ret_20"
    label = build_backtest_option_label(rows[0])
    assert "ret_20" in label and "k=20" in label


def test_build_equity_compare_wide_reads_parquet():
    root = Path("artifacts") / f"test_panel_bt_{uuid.uuid4().hex}"
    try:
        p1 = root / "bt1" / "equity_curve.parquet"
        p2 = root / "bt2" / "equity_curve.parquet"
        p1.parent.mkdir(parents=True, exist_ok=True)
        p2.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-03"],
                "equity": [100.0, 101.0],
            }
        ).to_parquet(p1, index=False)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-02", "2025-01-03"],
                "equity": [100.0, 99.0],
            }
        ).to_parquet(p2, index=False)
        backtests = [
            {
                "factor_name": "ret_20",
                "k": 20,
                "summary_path": str((root / "bt1" / "summary.json").resolve()),
                "equity_curve_path": str(p1.resolve()),
            },
            {
                "factor_name": "ret_10",
                "k": 30,
                "summary_path": str((root / "bt2" / "summary.json").resolve()),
                "equity_curve_path": str(p2.resolve()),
            },
        ]
        (root / "bt1" / "summary.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        (root / "bt2" / "summary.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
        wide = build_equity_compare_wide(backtests)
        assert "trade_date" in wide.columns
        assert len(wide.columns) >= 3
    finally:
        shutil.rmtree(root, ignore_errors=True)
