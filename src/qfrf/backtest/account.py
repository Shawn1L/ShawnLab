from __future__ import annotations

from dataclasses import dataclass

from qfrf.backtest.events import FillEvent


@dataclass
class Account:
    cash: float

    def apply_fill(self, fill: FillEvent) -> None:
        gross = float(fill.fill_price) * int(fill.quantity)
        fees = float(fill.commission) + float(fill.tax)
        if fill.side == "buy":
            self.cash -= gross + fees
        elif fill.side == "sell":
            self.cash += gross - fees
        else:
            raise ValueError(f"Unknown side: {fill.side}")
