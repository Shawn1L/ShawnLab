from __future__ import annotations

import math

import numpy as np
import pandas as pd


def build_equity_curve(equity_records: list[dict[str, object]]) -> pd.DataFrame:
    if not equity_records:
        return pd.DataFrame(columns=["trade_date", "cash", "holding_value", "equity", "daily_return"])
    df = pd.DataFrame(equity_records).copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce")
    df["equity"] = pd.to_numeric(df["equity"], errors="coerce")
    df["cash"] = pd.to_numeric(df["cash"], errors="coerce")
    df["holding_value"] = pd.to_numeric(df["holding_value"], errors="coerce")
    df = df.dropna(subset=["trade_date", "equity"]).sort_values("trade_date").reset_index(drop=True)
    df["daily_return"] = df["equity"].pct_change().fillna(0.0)
    return df


def _max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    return float(drawdown.min())


def summarize_performance(
    equity_curve: pd.DataFrame,
    *,
    trades: pd.DataFrame | None = None,
    benchmark_returns: pd.DataFrame | None = None,
) -> dict[str, float | int | str]:
    if equity_curve.empty:
        return {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "annualized_volatility": 0.0,
            "sharpe": 0.0,
            "max_drawdown": 0.0,
            "trade_count": 0,
        }

    eq = equity_curve.copy()
    n = len(eq)
    total_return = float(eq["equity"].iloc[-1] / eq["equity"].iloc[0] - 1.0) if n > 1 else 0.0
    ann_return = float((1.0 + total_return) ** (252.0 / max(n - 1, 1)) - 1.0) if n > 1 else 0.0
    daily_ret = pd.to_numeric(eq["daily_return"], errors="coerce").fillna(0.0)
    ann_vol = float(daily_ret.std(ddof=0) * math.sqrt(252.0))
    sharpe = float((daily_ret.mean() * 252.0) / ann_vol) if ann_vol > 0 else 0.0
    max_dd = _max_drawdown(eq["equity"])

    summary: dict[str, float | int | str] = {
        "total_return": total_return,
        "annualized_return": ann_return,
        "annualized_volatility": ann_vol,
        "sharpe": sharpe,
        "max_drawdown": max_dd,
        "trade_count": int(len(trades)) if trades is not None else 0,
    }

    if trades is not None and not trades.empty:
        traded_notional = pd.to_numeric(trades["notional"], errors="coerce").fillna(0.0).sum()
        avg_equity = pd.to_numeric(eq["equity"], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna().mean()
        turnover = float(traded_notional / avg_equity) if float(avg_equity) > 0 else 0.0
        summary["turnover"] = turnover

    if benchmark_returns is not None and not benchmark_returns.empty:
        bench = benchmark_returns.copy()
        bench["trade_date"] = pd.to_datetime(bench["trade_date"], errors="coerce")
        bench["benchmark_return"] = pd.to_numeric(bench["benchmark_return"], errors="coerce").fillna(0.0)
        merged = eq[["trade_date", "daily_return"]].merge(bench, on="trade_date", how="left").fillna(0.0)
        excess = merged["daily_return"] - merged["benchmark_return"]
        excess_cum = float((1.0 + excess).prod() - 1.0) if not merged.empty else 0.0
        summary["excess_return"] = excess_cum

    return summary
