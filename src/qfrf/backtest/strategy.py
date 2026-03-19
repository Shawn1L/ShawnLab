from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from qfrf.backtest.events import SignalEvent
from qfrf.backtest.selector import TopKSelector
from qfrf.backtest.signals import build_equal_weight_signal


class Strategy(ABC):
    @abstractmethod
    def should_rebalance(self, trade_date: str, index: int, trading_dates: list[str]) -> bool:
        raise NotImplementedError

    @abstractmethod
    def generate_signal(self, trade_date: str, factor_snapshot: pd.DataFrame) -> SignalEvent:
        raise NotImplementedError


class TopKFactorStrategy(Strategy):
    def __init__(self, *, factor_name: str, k: int, rebalance_freq: str = "daily", ascending: bool = False):
        self.factor_name = str(factor_name)
        self.k = int(k)
        self.rebalance_freq = str(rebalance_freq).lower()
        self.ascending = bool(ascending)
        if self.rebalance_freq not in {"daily", "weekly"}:
            raise ValueError("rebalance_freq must be one of: daily, weekly")
        self.selector = TopKSelector(k=self.k, ascending=self.ascending)

    def should_rebalance(self, trade_date: str, index: int, trading_dates: list[str]) -> bool:
        if self.rebalance_freq == "daily":
            return True
        if index == 0:
            return True
        cur = pd.Timestamp(trade_date)
        prev = pd.Timestamp(trading_dates[index - 1])
        return (cur.isocalendar().year, cur.isocalendar().week) != (
            prev.isocalendar().year,
            prev.isocalendar().week,
        )

    def generate_signal(self, trade_date: str, factor_snapshot: pd.DataFrame) -> SignalEvent:
        selected = self.selector.select(factor_snapshot)
        target_weights = build_equal_weight_signal(selected)
        return SignalEvent(trade_date=trade_date, factor_name=self.factor_name, target_weights=target_weights)
