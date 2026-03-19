from __future__ import annotations

import pandas as pd

from qfrf.backtest.account import Account
from qfrf.backtest.events import OrderEvent
from qfrf.backtest.execution import ExecutionConfig, ExecutionModel


def test_execution_costs_and_cash_deduction():
    model = ExecutionModel(
        ExecutionConfig(
            commission_rate=0.001,
            stamp_tax_rate=0.001,
            slippage_bps=10.0,
        )
    )
    snapshot = pd.DataFrame({"ts_code": ["a"], "open": [10.0]})
    orders = [
        OrderEvent(trade_date="2025-01-02", ts_code="a", side="buy", quantity=100),
        OrderEvent(trade_date="2025-01-03", ts_code="a", side="sell", quantity=100),
    ]

    buy_fill = model.execute_orders(trade_date="2025-01-02", orders=[orders[0]], snapshot=snapshot)[0]
    sell_fill = model.execute_orders(trade_date="2025-01-03", orders=[orders[1]], snapshot=snapshot)[0]

    assert round(buy_fill.fill_price, 6) == 10.01
    assert round(sell_fill.fill_price, 6) == 9.99
    assert buy_fill.tax == 0.0
    assert sell_fill.tax > 0.0

    account = Account(cash=10000.0)
    account.apply_fill(buy_fill)
    account.apply_fill(sell_fill)
    assert account.cash < 10000.0
