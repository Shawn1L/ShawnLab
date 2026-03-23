from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from qfrf.backtest.analytics import build_equity_curve, summarize_performance
from qfrf.backtest.datafeed import BacktestDataFeed
from qfrf.backtest.events import EventQueue, FillEvent, MarketEvent, OrderEvent, RebalanceEvent, SignalEvent
from qfrf.backtest.execution import ExecutionConfig, ExecutionModel
from qfrf.backtest.portfolio import Portfolio
from qfrf.backtest.risk import PortfolioConstraints
from qfrf.backtest.strategy import TopKFactorStrategy


@dataclass
class BacktestConfig:
    start: str
    end: str
    out_dir: str
    benchmark: str | None = None
    initial_cash: float = 1_000_000.0
    min_history: int = 60
    exclude_st: bool = True
    require_trading: bool = True
    commission_rate: float = 0.0003
    stamp_tax_rate: float = 0.001
    slippage_bps: float = 5.0
    lot_size: int = 1
    max_position_weight: float = 1.0


class BacktestEngine:
    def __init__(
        self,
        *,
        datafeed: BacktestDataFeed,
        strategy: TopKFactorStrategy,
        config: BacktestConfig,
    ):
        self.datafeed = datafeed
        self.strategy = strategy
        self.config = config
        self.portfolio = Portfolio(
            initial_cash=config.initial_cash,
            lot_size=config.lot_size,
            commission_rate=config.commission_rate,
            stamp_tax_rate=config.stamp_tax_rate,
            slippage_bps=config.slippage_bps,
        )
        self.execution = ExecutionModel(
            ExecutionConfig(
                commission_rate=config.commission_rate,
                stamp_tax_rate=config.stamp_tax_rate,
                slippage_bps=config.slippage_bps,
            )
        )
        self.constraints = PortfolioConstraints(max_position_weight=config.max_position_weight)

    def _filter_eligible(
        self,
        *,
        factor_snapshot: pd.DataFrame,
        market_snapshot: pd.DataFrame,
        history_count: dict[str, int],
    ) -> pd.DataFrame:
        if factor_snapshot.empty:
            return factor_snapshot
        market_cols = ["ts_code"]
        for col in ["trade_status", "is_st"]:
            if col in market_snapshot.columns:
                market_cols.append(col)
        merged = factor_snapshot.merge(
            market_snapshot[market_cols].drop_duplicates(subset=["ts_code"], keep="last"),
            on="ts_code",
            how="left",
        )
        merged["history_n"] = merged["ts_code"].astype(str).map(history_count).fillna(0).astype(int)
        if self.config.require_trading and "trade_status" in merged.columns:
            merged = merged[merged["trade_status"] == 1]
        if self.config.exclude_st and "is_st" in merged.columns:
            merged = merged[merged["is_st"] == 0]
        merged = merged[merged["history_n"] >= int(self.config.min_history)]
        return merged[["trade_date", "ts_code", "score"]].copy()

    def run(self) -> dict[str, object]:
        dates = self.datafeed.get_trading_dates(self.config.start, self.config.end)
        if len(dates) < 2:
            raise ValueError("Backtest requires at least 2 trading dates for T+1 execution.")

        pending_rebalance: RebalanceEvent | None = None
        history_count: dict[str, int] = {}
        events = EventQueue()
        start_ts = pd.Timestamp(self.config.start)
        warmup_dates = [
            d for d in self.datafeed.get_trading_dates("1990-01-01", self.config.start) if pd.Timestamp(d) < start_ts
        ]
        if warmup_dates:
            for dt in warmup_dates[-int(self.config.min_history) :]:
                warmup_snapshot = self.datafeed.get_snapshot(dt)
                if warmup_snapshot.empty:
                    continue
                for code in warmup_snapshot["ts_code"].astype(str).unique().tolist():
                    history_count[code] = int(history_count.get(code, 0)) + 1

        for idx, date_str in enumerate(dates):
            snapshot = self.datafeed.get_snapshot(date_str)
            market_event = MarketEvent(trade_date=date_str, snapshot=snapshot)
            events.put(market_event)
            while not events.empty():
                event = events.get()
                if event.event_type == "MARKET":
                    if pending_rebalance and pending_rebalance.execute_date == event.trade_date:
                        events.put(pending_rebalance)
                        pending_rebalance = None
                    if not event.snapshot.empty:
                        for code in event.snapshot["ts_code"].astype(str).unique().tolist():
                            history_count[code] = int(history_count.get(code, 0)) + 1
                    if idx >= len(dates) - 1:
                        continue
                    if not self.strategy.should_rebalance(event.trade_date, idx, dates):
                        continue
                    factor_snapshot = self.datafeed.get_factor_snapshot(event.trade_date, self.strategy.factor_name)
                    eligible = self._filter_eligible(
                        factor_snapshot=factor_snapshot,
                        market_snapshot=event.snapshot,
                        history_count=history_count,
                    )
                    signal = self.strategy.generate_signal(event.trade_date, eligible)
                    events.put(signal)
                elif event.event_type == "SIGNAL":
                    signal_event = SignalEvent(
                        trade_date=event.trade_date,
                        factor_name=event.factor_name,
                        target_weights=self.constraints.apply(dict(event.target_weights)),
                    )
                    pending_rebalance = RebalanceEvent(
                        trade_date=signal_event.trade_date,
                        execute_date=dates[idx + 1],
                        target_weights=signal_event.target_weights,
                    )
                elif event.event_type == "REBALANCE":
                    rebalance = RebalanceEvent(
                        trade_date=event.trade_date,
                        execute_date=event.execute_date,
                        target_weights=event.target_weights,
                    )
                    orders = self.portfolio.generate_orders(
                        trade_date=rebalance.execute_date,
                        target_weights=dict(rebalance.target_weights),
                        snapshot=market_event.snapshot,
                    )
                    for order in orders:
                        events.put(order)
                elif event.event_type == "ORDER":
                    order = OrderEvent(
                        trade_date=event.trade_date,
                        ts_code=event.ts_code,
                        side=event.side,
                        quantity=event.quantity,
                    )
                    fills = self.execution.execute_orders(
                        trade_date=order.trade_date,
                        orders=[order],
                        snapshot=market_event.snapshot,
                    )
                    for fill in fills:
                        events.put(fill)
                elif event.event_type == "FILL":
                    fill = FillEvent(
                        trade_date=event.trade_date,
                        ts_code=event.ts_code,
                        side=event.side,
                        quantity=event.quantity,
                        open_price=event.open_price,
                        fill_price=event.fill_price,
                        notional=event.notional,
                        commission=event.commission,
                        tax=event.tax,
                        slippage_cost=event.slippage_cost,
                    )
                    self.portfolio.apply_fills([fill])
                else:
                    raise ValueError(f"Unknown event type: {event.event_type}")
            # Record end-of-day state only after all events (including same-day fills) are processed.
            self.portfolio.mark_to_market(trade_date=date_str, snapshot=snapshot)

        out_dir = Path(self.config.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        equity_curve = build_equity_curve(self.portfolio.equity_records)
        trades_df = pd.DataFrame(self.portfolio.trade_records)
        positions_df = pd.DataFrame(self.portfolio.position_records)
        benchmark_df = self.datafeed.get_benchmark_returns(
            self.config.start,
            self.config.end,
            self.config.benchmark,
        )
        summary = summarize_performance(
            equity_curve,
            trades=trades_df,
            benchmark_returns=benchmark_df,
        )
        summary["start"] = pd.Timestamp(dates[0]).strftime("%Y-%m-%d")
        summary["end"] = pd.Timestamp(dates[-1]).strftime("%Y-%m-%d")
        summary["benchmark"] = self.config.benchmark or ""
        summary["factor_name"] = self.strategy.factor_name
        summary["k"] = int(self.strategy.k)
        summary["rebalance_freq"] = self.strategy.rebalance_freq
        summary["max_position_weight"] = float(self.config.max_position_weight)

        equity_curve.to_parquet(out_dir / "equity_curve.parquet", index=False)
        trades_df.to_parquet(out_dir / "trades.parquet", index=False)
        positions_df.to_parquet(out_dir / "positions.parquet", index=False)
        (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "done.marker").write_text(
            json.dumps({"status": "done", "generated_at_utc": pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}),
            encoding="utf-8",
        )
        return summary
