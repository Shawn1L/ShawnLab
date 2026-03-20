from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def _safe_read_json(path: str) -> dict[str, Any]:
    p = Path(str(path))
    if not p.exists():
        return {}
    try:
        payload = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def build_backtest_table(backtests: list[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for bt in backtests:
        if not isinstance(bt, dict):
            continue
        summary = _safe_read_json(str(bt.get("summary_path", "")))
        rows.append(
            {
                "factor_name": bt.get("factor_name"),
                "start": bt.get("start"),
                "end": bt.get("end"),
                "k": bt.get("k"),
                "rebalance_freq": bt.get("rebalance_freq"),
                "generated_at": bt.get("generated_at"),
                "summary_path": bt.get("summary_path"),
                "total_return": summary.get("total_return", bt.get("total_return")),
                "sharpe": summary.get("sharpe", bt.get("sharpe")),
                "max_drawdown": summary.get("max_drawdown", bt.get("max_drawdown")),
                "trade_count": summary.get("trade_count", bt.get("trade_count")),
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=[
                "factor_name",
                "start",
                "end",
                "k",
                "rebalance_freq",
                "generated_at",
                "summary_path",
                "total_return",
                "sharpe",
                "max_drawdown",
                "trade_count",
            ]
        )
    return pd.DataFrame(rows).sort_values("generated_at", ascending=False).reset_index(drop=True)


def build_backtest_option_label(bt: dict[str, Any]) -> str:
    return (
        f"{bt.get('generated_at','')} | {bt.get('factor_name','')} | "
        f"k={bt.get('k','')} | {bt.get('rebalance_freq','')} | {Path(str(bt.get('summary_path',''))).name}"
    )


def build_equity_compare_wide(backtests: list[dict[str, Any]], *, max_points: int = 2000) -> pd.DataFrame:
    merged: pd.DataFrame | None = None
    for bt in backtests:
        if not isinstance(bt, dict):
            continue
        eq_path = str(bt.get("equity_curve_path", "")).strip()
        if not eq_path:
            continue
        p = Path(eq_path)
        if not p.exists():
            continue
        try:
            eq = pd.read_parquet(p)
        except Exception:
            continue
        if eq.empty or not {"trade_date", "equity"}.issubset(set(eq.columns)):
            continue
        work = eq[["trade_date", "equity"]].copy()
        work["trade_date"] = pd.to_datetime(work["trade_date"], errors="coerce")
        work["equity"] = pd.to_numeric(work["equity"], errors="coerce")
        work = work.dropna(subset=["trade_date", "equity"]).sort_values("trade_date").reset_index(drop=True)
        if work.empty:
            continue
        factor = str(bt.get("factor_name", ""))
        k = bt.get("k")
        rid = str(Path(str(bt.get("summary_path", "")).strip()).parent.name)
        col = f"{factor}|k={k}|{rid[-6:]}"
        work = work.rename(columns={"equity": col})
        if merged is None:
            merged = work
        else:
            merged = merged.merge(work, on="trade_date", how="outer")
    if merged is None:
        return pd.DataFrame(columns=["trade_date"])
    merged = merged.sort_values("trade_date").reset_index(drop=True)
    if len(merged) > int(max_points):
        step = max(1, int(len(merged) / int(max_points)))
        merged = merged.iloc[::step].reset_index(drop=True)
    return merged
