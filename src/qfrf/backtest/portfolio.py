from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from qfrf.backtest.account import Account
from qfrf.backtest.events import FillEvent, OrderEvent


@dataclass
class Portfolio:
    initial_cash: float
    lot_size: int = 1
    commission_rate: float = 0.0
    stamp_tax_rate: float = 0.0
    slippage_bps: float = 0.0
    account: Account = field(init=False)
    positions: dict[str, int] = field(default_factory=dict)
    trade_records: list[dict[str, object]] = field(default_factory=list)
    position_records: list[dict[str, object]] = field(default_factory=list)
    equity_records: list[dict[str, object]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.account = Account(cash=float(self.initial_cash))
        self.lot_size = max(1, int(self.lot_size))
        self.commission_rate = max(0.0, float(self.commission_rate))
        self.stamp_tax_rate = max(0.0, float(self.stamp_tax_rate))
        self.slippage_bps = max(0.0, float(self.slippage_bps))

    def _buy_unit_cash(self, px: float) -> float:
        fill_px = float(px) * (1.0 + self.slippage_bps / 10000.0)
        return fill_px * (1.0 + self.commission_rate)

    def _sell_unit_cash(self, px: float) -> float:
        fill_px = float(px) * (1.0 - self.slippage_bps / 10000.0)
        fee_rate = self.commission_rate + self.stamp_tax_rate
        return fill_px * (1.0 - fee_rate)

    @staticmethod
    def _price_map(snapshot: pd.DataFrame, price_col: str) -> dict[str, float]:
        if snapshot.empty or price_col not in snapshot.columns:
            return {}
        work = snapshot[["ts_code", price_col]].copy()
        work["ts_code"] = work["ts_code"].astype(str)
        work[price_col] = pd.to_numeric(work[price_col], errors="coerce")
        work = work.dropna(subset=["ts_code", price_col]).drop_duplicates(subset=["ts_code"], keep="last")
        return dict(zip(work["ts_code"], work[price_col]))

    def holdings_value(self, snapshot: pd.DataFrame, *, price_col: str) -> float:
        price_map = self._price_map(snapshot, price_col)
        value = 0.0
        for code, qty in self.positions.items():
            px = float(price_map.get(code, 0.0))
            value += float(qty) * px
        return float(value)

    def total_equity(self, snapshot: pd.DataFrame, *, price_col: str) -> float:
        return float(self.account.cash + self.holdings_value(snapshot, price_col=price_col))

    def generate_orders(
        self,
        *,
        trade_date: str,
        target_weights: dict[str, float],
        snapshot: pd.DataFrame,
    ) -> list[OrderEvent]:
        if snapshot.empty:
            return []
        open_map = self._price_map(snapshot, "open")
        trade_status_map = self._price_map(snapshot, "trade_status")
        current_equity = self.total_equity(snapshot, price_col="open")
        if current_equity <= 0:
            return []

        current_codes = set(self.positions.keys())
        target_codes = {c for c, w in target_weights.items() if float(w) > 0}
        union_codes = sorted(current_codes | target_codes)
        sell_orders: list[OrderEvent] = []
        buy_candidates: list[tuple[str, int, float]] = []
        for code in union_codes:
            px = float(open_map.get(code, 0.0))
            tradable = int(trade_status_map.get(code, 0.0)) == 1 and px > 0
            if not tradable:
                continue
            current_qty = int(self.positions.get(code, 0))
            current_val = current_qty * px
            target_val = current_equity * float(target_weights.get(code, 0.0))
            delta_val = target_val - current_val
            raw_qty = int(abs(delta_val) / px)
            adj_qty = (raw_qty // self.lot_size) * self.lot_size
            if adj_qty <= 0:
                continue
            side = "buy" if delta_val > 0 else "sell"
            if side == "sell":
                adj_qty = min(adj_qty, current_qty)
            if adj_qty > 0:
                if side == "sell":
                    sell_orders.append(OrderEvent(trade_date=trade_date, ts_code=code, side=side, quantity=adj_qty))
                else:
                    buy_candidates.append((code, adj_qty, px))

        orders: list[OrderEvent] = []
        available_cash = float(self.account.cash)
        for order in sell_orders:
            px = float(open_map.get(order.ts_code, 0.0))
            if px <= 0:
                continue
            orders.append(order)
            available_cash += float(order.quantity) * self._sell_unit_cash(px)

        for code, desired_qty, px in buy_candidates:
            unit_cash = self._buy_unit_cash(px)
            if unit_cash <= 0:
                continue
            affordable = int(available_cash / unit_cash)
            affordable = (affordable // self.lot_size) * self.lot_size
            qty = min(desired_qty, affordable)
            if qty <= 0:
                continue
            orders.append(OrderEvent(trade_date=trade_date, ts_code=code, side="buy", quantity=qty))
            available_cash -= float(qty) * unit_cash
        return orders

    def apply_fills(self, fills: list[FillEvent]) -> None:
        for fill in fills:
            code = str(fill.ts_code)
            qty = int(fill.quantity)
            if fill.side == "buy":
                self.positions[code] = int(self.positions.get(code, 0)) + qty
            elif fill.side == "sell":
                next_qty = int(self.positions.get(code, 0)) - qty
                if next_qty <= 0:
                    self.positions.pop(code, None)
                else:
                    self.positions[code] = next_qty
            else:
                raise ValueError(f"Unknown fill side: {fill.side}")

            self.account.apply_fill(fill)
            self.trade_records.append(
                {
                    "trade_date": fill.trade_date,
                    "ts_code": code,
                    "side": fill.side,
                    "quantity": qty,
                    "open_price": float(fill.open_price),
                    "fill_price": float(fill.fill_price),
                    "notional": float(fill.notional),
                    "commission": float(fill.commission),
                    "tax": float(fill.tax),
                    "slippage_cost": float(fill.slippage_cost),
                }
            )

    def mark_to_market(self, *, trade_date: str, snapshot: pd.DataFrame) -> None:
        close_map = self._price_map(snapshot, "close")
        holding_value = 0.0
        for code, qty in sorted(self.positions.items()):
            price = float(close_map.get(code, 0.0))
            market_value = float(qty) * price
            holding_value += market_value
            self.position_records.append(
                {
                    "trade_date": trade_date,
                    "ts_code": code,
                    "quantity": int(qty),
                    "close_price": price,
                    "market_value": market_value,
                }
            )
        equity = float(self.account.cash + holding_value)
        self.equity_records.append(
            {
                "trade_date": trade_date,
                "cash": float(self.account.cash),
                "holding_value": float(holding_value),
                "equity": equity,
            }
        )
