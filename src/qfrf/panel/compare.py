from __future__ import annotations

from typing import Any

import pandas as pd

from qfrf.panel.detail import build_coverage_timeline_df


def _row_matches(
    row: dict[str, Any],
    *,
    label_names: list[str] | None = None,
    quantiles: list[int] | None = None,
    date_ranges: list[str] | None = None,
    preprocessing_hashes: list[str] | None = None,
) -> bool:
    if label_names:
        if str(row.get("label_name", "")) not in set(str(x) for x in label_names):
            return False
    if quantiles:
        if int(row.get("n_quantiles", 0) or 0) not in set(int(x) for x in quantiles):
            return False
    if date_ranges:
        key = f"{row.get('start_date', '')}~{row.get('end_date', '')}"
        if str(key) not in set(str(x) for x in date_ranges):
            return False
    if preprocessing_hashes:
        if str(row.get("preprocessing_hash", "")) not in set(str(x) for x in preprocessing_hashes):
            return False
    return True


def filter_compare_candidates(
    rows: list[dict[str, Any]],
    *,
    factor_names: list[str],
    label_names: list[str] | None = None,
    quantiles: list[int] | None = None,
    date_ranges: list[str] | None = None,
    preprocessing_hashes: list[str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    factor_set = set(str(x) for x in factor_names if str(x))
    out: dict[str, list[dict[str, Any]]] = {f: [] for f in factor_set}
    for r in rows:
        if not isinstance(r, dict):
            continue
        factor = str(r.get("factor_name", ""))
        if factor not in factor_set:
            continue
        if not _row_matches(
            r,
            label_names=label_names,
            quantiles=quantiles,
            date_ranges=date_ranges,
            preprocessing_hashes=preprocessing_hashes,
        ):
            continue
        out[factor].append(r)
    for f in out:
        out[f].sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    return out


def build_record_label(row: dict[str, Any]) -> str:
    generated_at = str(row.get("generated_at", ""))
    label = str(row.get("label_name", ""))
    nq = int(row.get("n_quantiles", 0) or 0)
    dr = f"{row.get('start_date', '')}~{row.get('end_date', '')}"
    rid = str(row.get("result_id", ""))
    return f"{generated_at} | {label} | q={nq} | {dr} | {rid}"


def build_comparison_summary(records: list[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for r in records:
        metrics = r.get("summary_metrics", {})
        if not isinstance(metrics, dict):
            metrics = {}
        rows.append(
            {
                "factor_name": r.get("factor_name"),
                "label_name": r.get("label_name"),
                "date_range": f"{r.get('start_date', '')}~{r.get('end_date', '')}",
                "n_quantiles": r.get("n_quantiles"),
                "generated_at": r.get("generated_at"),
                "result_id": r.get("result_id"),
                "ic_ir": metrics.get("ic_ir"),
                "mean_ic": metrics.get("mean_ic"),
                "spread_ir": metrics.get("spread_ir"),
                "avg_daily_coverage": metrics.get("avg_daily_coverage"),
                "valid_days": metrics.get("valid_days"),
            }
        )
    return pd.DataFrame(rows)


def metric_series_from_artifacts(
    artifacts: dict[str, pd.DataFrame],
    *,
    metric_key: str,
) -> pd.DataFrame:
    if metric_key == "rolling_mean_ic":
        df = artifacts.get("rolling_ic", pd.DataFrame())
        if df.empty or not {"trade_date", "rolling_mean_ic"}.issubset(set(df.columns)):
            return pd.DataFrame(columns=["trade_date", "value"])
        out = df[["trade_date", "rolling_mean_ic"]].copy()
        out = out.rename(columns={"rolling_mean_ic": "value"})
    elif metric_key == "spread_return":
        df = artifacts.get("daily_spread", pd.DataFrame())
        if df.empty or not {"trade_date", "spread_return"}.issubset(set(df.columns)):
            return pd.DataFrame(columns=["trade_date", "value"])
        out = df[["trade_date", "spread_return"]].copy().rename(columns={"spread_return": "value"})
    elif metric_key == "coverage_ratio":
        df = build_coverage_timeline_df(artifacts.get("daily_load_stats", pd.DataFrame()))
        if df.empty or not {"trade_date", "coverage_ratio"}.issubset(set(df.columns)):
            return pd.DataFrame(columns=["trade_date", "value"])
        out = df[["trade_date", "coverage_ratio"]].copy().rename(columns={"coverage_ratio": "value"})
    else:
        return pd.DataFrame(columns=["trade_date", "value"])
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="coerce")
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    return out.dropna(subset=["trade_date"]).reset_index(drop=True)


def build_metric_wide_dataframe(
    records: list[dict[str, Any]],
    artifacts_by_id: dict[str, dict[str, pd.DataFrame]],
    *,
    metric_key: str,
) -> pd.DataFrame:
    merged: pd.DataFrame | None = None
    for rec in records:
        rid = str(rec.get("result_id", ""))
        factor = str(rec.get("factor_name", ""))
        if not rid or not factor:
            continue
        series = metric_series_from_artifacts(artifacts_by_id.get(rid, {}), metric_key=metric_key)
        if series.empty:
            continue
        col_name = factor
        if merged is not None and col_name in set(merged.columns):
            col_name = f"{factor}_{rid[:6]}"
        series = series.rename(columns={"value": col_name})
        if merged is None:
            merged = series
        else:
            merged = merged.merge(series, on="trade_date", how="outer")
    if merged is None:
        return pd.DataFrame(columns=["trade_date"])
    return merged.sort_values("trade_date").reset_index(drop=True)


def build_comparison_markdown(
    *,
    records: list[dict[str, Any]],
    metric_key: str,
    axis_mode: str,
) -> str:
    lines = [
        "# Multi-Factor Comparison Report",
        "",
        f"- Metric: {metric_key}",
        f"- Axis Mode: {axis_mode}",
        "",
        "## Selected Results",
    ]
    for r in records:
        lines.append(
            "- "
            + f"{r.get('factor_name','')} | {r.get('label_name','')} | q={r.get('n_quantiles','')} | "
            + f"{r.get('start_date','')}~{r.get('end_date','')} | {r.get('result_id','')}"
        )
    return "\n".join(lines) + "\n"
