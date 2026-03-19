from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Mapping

import pandas as pd


@dataclass(frozen=True)
class Event:
    event_type: str
    trade_date: str


@dataclass(frozen=True)
class MarketEvent(Event):
    snapshot: pd.DataFrame = field(default_factory=pd.DataFrame)

    def __init__(self, trade_date: str, snapshot: pd.DataFrame):
        object.__setattr__(self, "event_type", "MARKET")
        object.__setattr__(self, "trade_date", trade_date)
        object.__setattr__(self, "snapshot", snapshot)


@dataclass(frozen=True)
class SignalEvent(Event):
    factor_name: str
    target_weights: Mapping[str, float]

    def __init__(self, trade_date: str, factor_name: str, target_weights: Mapping[str, float]):
        object.__setattr__(self, "event_type", "SIGNAL")
        object.__setattr__(self, "trade_date", trade_date)
        object.__setattr__(self, "factor_name", factor_name)
        object.__setattr__(self, "target_weights", dict(target_weights))


@dataclass(frozen=True)
class RebalanceEvent(Event):
    execute_date: str
    target_weights: Mapping[str, float]

    def __init__(self, trade_date: str, execute_date: str, target_weights: Mapping[str, float]):
        object.__setattr__(self, "event_type", "REBALANCE")
        object.__setattr__(self, "trade_date", trade_date)
        object.__setattr__(self, "execute_date", execute_date)
        object.__setattr__(self, "target_weights", dict(target_weights))


@dataclass(frozen=True)
class OrderEvent(Event):
    ts_code: str
    side: str
    quantity: int

    def __init__(self, trade_date: str, ts_code: str, side: str, quantity: int):
        object.__setattr__(self, "event_type", "ORDER")
        object.__setattr__(self, "trade_date", trade_date)
        object.__setattr__(self, "ts_code", str(ts_code))
        object.__setattr__(self, "side", str(side).lower())
        object.__setattr__(self, "quantity", int(quantity))


@dataclass(frozen=True)
class FillEvent(Event):
    ts_code: str
    side: str
    quantity: int
    open_price: float
    fill_price: float
    notional: float
    commission: float
    tax: float
    slippage_cost: float

    def __init__(
        self,
        trade_date: str,
        ts_code: str,
        side: str,
        quantity: int,
        open_price: float,
        fill_price: float,
        notional: float,
        commission: float,
        tax: float,
        slippage_cost: float,
    ):
        object.__setattr__(self, "event_type", "FILL")
        object.__setattr__(self, "trade_date", trade_date)
        object.__setattr__(self, "ts_code", str(ts_code))
        object.__setattr__(self, "side", str(side).lower())
        object.__setattr__(self, "quantity", int(quantity))
        object.__setattr__(self, "open_price", float(open_price))
        object.__setattr__(self, "fill_price", float(fill_price))
        object.__setattr__(self, "notional", float(notional))
        object.__setattr__(self, "commission", float(commission))
        object.__setattr__(self, "tax", float(tax))
        object.__setattr__(self, "slippage_cost", float(slippage_cost))


class EventQueue:
    def __init__(self):
        self._q: deque[Event] = deque()

    def put(self, event: Event) -> None:
        self._q.append(event)

    def get(self) -> Event:
        return self._q.popleft()

    def empty(self) -> bool:
        return len(self._q) == 0
