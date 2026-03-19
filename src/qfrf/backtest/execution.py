from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from qfrf.backtest.events import FillEvent, OrderEvent


@dataclass
class ExecutionConfig:
    commission_rate: float = 0.0003
    stamp_tax_rate: float = 0.001
    slippage_bps: float = 5.0


class ExecutionModel:
    def __init__(self, config: ExecutionConfig | None = None):
        self.config = config or ExecutionConfig()

    @staticmethod
    def _open_price_map(snapshot: pd.DataFrame) -> dict[str, float]:
        if snapshot.empty or "open" not in snapshot.columns:
            return {}
        work = snapshot[["ts_code", "open"]].copy()
        work["ts_code"] = work["ts_code"].astype(str)
        work["open"] = pd.to_numeric(work["open"], errors="coerce")
        work = work.dropna(subset=["ts_code", "open"]).drop_duplicates(subset=["ts_code"], keep="last")
        return dict(zip(work["ts_code"], work["open"]))

    def execute_orders(self, *, trade_date: str, orders: list[OrderEvent], snapshot: pd.DataFrame) -> list[FillEvent]:
        price_map = self._open_price_map(snapshot)
        fills: list[FillEvent] = []
        slip = float(self.config.slippage_bps) / 10000.0
        for order in orders:
            px = float(price_map.get(order.ts_code, 0.0))
            if px <= 0:
                continue
            if order.side == "buy":
                fill_px = px * (1.0 + slip)
            else:
                fill_px = px * (1.0 - slip)
            qty = int(order.quantity)
            notional = float(fill_px * qty)
            commission = float(notional * float(self.config.commission_rate))
            tax = float(notional * float(self.config.stamp_tax_rate)) if order.side == "sell" else 0.0
            slippage_cost = float(abs(fill_px - px) * qty)
            fills.append(
                FillEvent(
                    trade_date=trade_date,
                    ts_code=order.ts_code,
                    side=order.side,
                    quantity=qty,
                    open_price=px,
                    fill_price=fill_px,
                    notional=notional,
                    commission=commission,
                    tax=tax,
                    slippage_cost=slippage_cost,
                )
            )
        return fills
