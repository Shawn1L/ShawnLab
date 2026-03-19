from __future__ import annotations

import pandas as pd

from qfrf.backtest.events import FillEvent
from qfrf.backtest.execution import ExecutionConfig, ExecutionModel
from qfrf.backtest.portfolio import Portfolio


def test_equal_weight_rebalance_generates_expected_orders():
    portfolio = Portfolio(initial_cash=1000.0, lot_size=1)
    snapshot = pd.DataFrame(
        {
            "ts_code": ["a", "b"],
            "open": [10.0, 20.0],
            "close": [10.2, 19.8],
            "trade_status": [1, 1],
        }
    )
    target_weights = {"a": 0.5, "b": 0.5}
    orders = portfolio.generate_orders(trade_date="2025-01-02", target_weights=target_weights, snapshot=snapshot)
    got = {(o.ts_code, o.side, o.quantity) for o in orders}
    assert got == {("a", "buy", 50), ("b", "buy", 25)}


def test_mark_to_market_after_fill():
    portfolio = Portfolio(initial_cash=1000.0, lot_size=1)
    portfolio.apply_fills(
        [
            FillEvent(
                trade_date="2025-01-02",
                ts_code="a",
                side="buy",
                quantity=10,
                open_price=10.0,
                fill_price=10.0,
                notional=100.0,
                commission=0.0,
                tax=0.0,
                slippage_cost=0.0,
            )
        ]
    )
    snapshot = pd.DataFrame({"ts_code": ["a"], "close": [11.0], "open": [11.0], "trade_status": [1]})
    portfolio.mark_to_market(trade_date="2025-01-02", snapshot=snapshot)
    assert portfolio.equity_records[-1]["equity"] == 1010.0


def test_generate_orders_reserves_cash_for_costs():
    portfolio = Portfolio(
        initial_cash=1000.0,
        lot_size=1,
        commission_rate=0.001,
        stamp_tax_rate=0.001,
        slippage_bps=10.0,
    )
    snapshot = pd.DataFrame(
        {
            "ts_code": ["a", "b"],
            "open": [10.0, 20.0],
            "close": [10.0, 20.0],
            "trade_status": [1, 1],
        }
    )
    orders = portfolio.generate_orders(
        trade_date="2025-01-02",
        target_weights={"a": 0.5, "b": 0.5},
        snapshot=snapshot,
    )

    model = ExecutionModel(
        ExecutionConfig(
            commission_rate=0.001,
            stamp_tax_rate=0.001,
            slippage_bps=10.0,
        )
    )
    fills = model.execute_orders(trade_date="2025-01-02", orders=orders, snapshot=snapshot)
    portfolio.apply_fills(fills)
    assert portfolio.account.cash >= -1e-9
