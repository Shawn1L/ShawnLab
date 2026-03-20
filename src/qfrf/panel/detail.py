from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _safe_read_parquet(path: str) -> pd.DataFrame:
    p = Path(str(path))
    if not str(path).strip() or (not p.exists()):
        return pd.DataFrame()
    try:
        return pd.read_parquet(p)
    except Exception:
        return pd.DataFrame()


def load_detail_artifacts(record: dict[str, Any]) -> dict[str, pd.DataFrame]:
    paths = record.get("artifact_paths", {})
    if not isinstance(paths, dict):
        paths = {}
    daily_ic = _safe_read_parquet(str(paths.get("daily_ic_parquet", "")))
    rolling_ic = _safe_read_parquet(str(paths.get("rolling_ic_parquet", "")))
    daily_quantile_returns = _safe_read_parquet(str(paths.get("daily_quantile_returns_parquet", "")))
    daily_spread = _safe_read_parquet(str(paths.get("daily_spread_parquet", "")))
    factor_distribution = _safe_read_parquet(str(paths.get("factor_distribution_parquet", "")))
    daily_load_stats = _safe_read_parquet(str(paths.get("daily_load_stats_parquet", "")))

    if not daily_ic.empty and "trade_date" in daily_ic.columns:
        daily_ic = daily_ic.copy()
        daily_ic["trade_date"] = pd.to_datetime(daily_ic["trade_date"], errors="coerce")
        daily_ic = daily_ic.sort_values("trade_date").reset_index(drop=True)

    if not rolling_ic.empty and "trade_date" in rolling_ic.columns:
        rolling_ic = rolling_ic.copy()
        rolling_ic["trade_date"] = pd.to_datetime(rolling_ic["trade_date"], errors="coerce")
        rolling_ic = rolling_ic.sort_values("trade_date").reset_index(drop=True)

    if not daily_quantile_returns.empty and "trade_date" in daily_quantile_returns.columns:
        daily_quantile_returns = daily_quantile_returns.copy()
        daily_quantile_returns["trade_date"] = pd.to_datetime(daily_quantile_returns["trade_date"], errors="coerce")
        daily_quantile_returns = daily_quantile_returns.sort_values(["trade_date", "quantile"]).reset_index(drop=True)

    if not daily_spread.empty and "trade_date" in daily_spread.columns:
        daily_spread = daily_spread.copy()
        daily_spread["trade_date"] = pd.to_datetime(daily_spread["trade_date"], errors="coerce")
        daily_spread = daily_spread.sort_values("trade_date").reset_index(drop=True)

    if not factor_distribution.empty and "trade_date" in factor_distribution.columns:
        factor_distribution = factor_distribution.copy()
        factor_distribution["trade_date"] = pd.to_datetime(factor_distribution["trade_date"], errors="coerce")
        factor_distribution = factor_distribution.sort_values(["trade_date", "quantile"]).reset_index(drop=True)

    if not daily_load_stats.empty and "trade_date" in daily_load_stats.columns:
        daily_load_stats = daily_load_stats.copy()
        daily_load_stats["trade_date"] = pd.to_datetime(daily_load_stats["trade_date"], errors="coerce")
        daily_load_stats = daily_load_stats.sort_values("trade_date").reset_index(drop=True)

    return {
        "daily_ic": daily_ic,
        "rolling_ic": rolling_ic,
        "daily_quantile_returns": daily_quantile_returns,
        "daily_spread": daily_spread,
        "factor_distribution": factor_distribution,
        "daily_load_stats": daily_load_stats,
    }


def build_detail_context(record: dict[str, Any]) -> dict[str, str]:
    return {
        "result_id": str(record.get("result_id", "")),
        "group_key": str(record.get("group_key", "")),
        "factor_name": str(record.get("factor_name", "")),
        "label_name": str(record.get("label_name", "")),
        "start_date": str(record.get("start_date", "")),
        "end_date": str(record.get("end_date", "")),
        "generated_at": str(record.get("generated_at", "")),
    }


def missing_artifact_message(artifact_name: str) -> str:
    return f"当前版本缺少 `{artifact_name}` 产物，无法绘制该图。"


def build_daily_ic_chart_df(daily_ic: pd.DataFrame) -> pd.DataFrame:
    if daily_ic.empty:
        return pd.DataFrame(columns=["trade_date", "ic", "rank_ic"])
    cols = [c for c in ["trade_date", "ic", "rank_ic"] if c in daily_ic.columns]
    out = daily_ic[cols].copy()
    for c in ["ic", "rank_ic"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.dropna(subset=["trade_date"]).reset_index(drop=True)


def build_rolling_ic_chart_df(rolling_ic: pd.DataFrame) -> pd.DataFrame:
    if rolling_ic.empty:
        return pd.DataFrame(columns=["trade_date", "rolling_mean_ic", "rolling_mean_rank_ic"])
    cols = [c for c in ["trade_date", "rolling_mean_ic", "rolling_mean_rank_ic"] if c in rolling_ic.columns]
    out = rolling_ic[cols].copy()
    for c in ["rolling_mean_ic", "rolling_mean_rank_ic"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out.dropna(subset=["trade_date"]).reset_index(drop=True)


def build_quantile_returns_chart_df(daily_quantile_returns: pd.DataFrame) -> pd.DataFrame:
    if daily_quantile_returns.empty:
        return pd.DataFrame(columns=["trade_date"])
    req = {"trade_date", "quantile", "avg_label"}
    if not req.issubset(set(daily_quantile_returns.columns)):
        return pd.DataFrame(columns=["trade_date"])
    work = daily_quantile_returns[list(req)].copy()
    work["avg_label"] = pd.to_numeric(work["avg_label"], errors="coerce")
    work["quantile"] = pd.to_numeric(work["quantile"], errors="coerce").astype("Int64")
    pivot = (
        work.pivot_table(index="trade_date", columns="quantile", values="avg_label", aggfunc="mean")
        .sort_index()
        .reset_index()
    )
    rename_map = {c: f"Q{int(c)}" for c in pivot.columns if c != "trade_date"}
    return pivot.rename(columns=rename_map)


def build_spread_chart_df(daily_spread: pd.DataFrame) -> pd.DataFrame:
    if daily_spread.empty:
        return pd.DataFrame(columns=["trade_date", "spread_return"])
    if not {"trade_date", "spread_return"}.issubset(set(daily_spread.columns)):
        return pd.DataFrame(columns=["trade_date", "spread_return"])
    out = daily_spread[["trade_date", "spread_return"]].copy()
    out["spread_return"] = pd.to_numeric(out["spread_return"], errors="coerce")
    return out.dropna(subset=["trade_date"]).reset_index(drop=True)


def build_coverage_timeline_df(daily_load_stats: pd.DataFrame) -> pd.DataFrame:
    if daily_load_stats.empty:
        return pd.DataFrame(columns=["trade_date", "sample_n", "coverage_ratio"])
    required = {"trade_date", "factor_rows", "merged_rows"}
    if not required.issubset(set(daily_load_stats.columns)):
        return pd.DataFrame(columns=["trade_date", "sample_n", "coverage_ratio"])
    out = daily_load_stats[["trade_date", "factor_rows", "merged_rows"]].copy()
    out["factor_rows"] = pd.to_numeric(out["factor_rows"], errors="coerce")
    out["merged_rows"] = pd.to_numeric(out["merged_rows"], errors="coerce")
    base = out["factor_rows"].replace(0, np.nan)
    out["sample_n"] = out["merged_rows"]
    out["coverage_ratio"] = out["merged_rows"] / base
    out = out.dropna(subset=["trade_date"]).reset_index(drop=True)
    return out[["trade_date", "sample_n", "coverage_ratio"]]


def build_factor_distribution_hist_df(factor_distribution: pd.DataFrame) -> pd.DataFrame:
    if factor_distribution.empty:
        return pd.DataFrame(columns=["quantile", "n"])
    if not {"quantile", "n"}.issubset(set(factor_distribution.columns)):
        return pd.DataFrame(columns=["quantile", "n"])
    out = factor_distribution[["quantile", "n"]].copy()
    out["quantile"] = pd.to_numeric(out["quantile"], errors="coerce").astype("Int64")
    out["n"] = pd.to_numeric(out["n"], errors="coerce")
    agg = out.groupby("quantile", dropna=True)["n"].mean().reset_index().sort_values("quantile")
    agg["quantile"] = agg["quantile"].astype(int).astype(str).radd("Q")
    return agg


def build_ic_histogram_df(daily_ic: pd.DataFrame, *, bins: int = 20) -> pd.DataFrame:
    if daily_ic.empty or "ic" not in daily_ic.columns:
        return pd.DataFrame(columns=["bin", "count"])
    series = pd.to_numeric(daily_ic["ic"], errors="coerce").dropna()
    if series.empty:
        return pd.DataFrame(columns=["bin", "count"])
    counts, edges = np.histogram(series.values, bins=max(5, int(bins)))
    labels = [f"{edges[i]:.3f}..{edges[i+1]:.3f}" for i in range(len(edges) - 1)]
    return pd.DataFrame({"bin": labels, "count": counts})
