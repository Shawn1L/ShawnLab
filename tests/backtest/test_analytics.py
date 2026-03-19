from __future__ import annotations

from qfrf.backtest.analytics import build_equity_curve, summarize_performance


def test_equity_curve_and_summary():
    records = [
        {"trade_date": "2025-01-02", "cash": 100.0, "holding_value": 900.0, "equity": 1000.0},
        {"trade_date": "2025-01-03", "cash": 100.0, "holding_value": 920.0, "equity": 1020.0},
        {"trade_date": "2025-01-06", "cash": 100.0, "holding_value": 910.0, "equity": 1010.0},
    ]
    curve = build_equity_curve(records)
    summary = summarize_performance(curve)
    assert len(curve) == 3
    assert round(float(curve["daily_return"].iloc[1]), 6) == 0.02
    assert round(float(summary["total_return"]), 6) == 0.01
    assert float(summary["max_drawdown"]) <= 0.0
