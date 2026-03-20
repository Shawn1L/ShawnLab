from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def _safe_read_json(path: str | Path) -> dict[str, Any] | None:
    p = Path(str(path))
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_coverage_csv(path: str | Path) -> pd.DataFrame:
    p = Path(str(path))
    if not p.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(p)
    except Exception:
        return pd.DataFrame()


def build_nan_coverage_dataframe(index_payload: dict[str, Any]) -> pd.DataFrame:
    reports = index_payload.get("coverage_reports", [])
    if not isinstance(reports, list):
        return pd.DataFrame(columns=["factor_name"])
    rows: list[dict[str, Any]] = []
    for report in reports:
        if not isinstance(report, dict):
            continue
        csv_path = str(report.get("csv_path", ""))
        json_path = str(report.get("json_path", ""))
        generated_at = str(report.get("generated_at", ""))
        csv_df = _load_coverage_csv(csv_path)
        if not csv_df.empty:
            cols = {str(c) for c in csv_df.columns}
            factor_col = "factor_name" if "factor_name" in cols else ("factor" if "factor" in cols else "")
            if factor_col:
                for _, r in csv_df.iterrows():
                    item = {"report_generated_at": generated_at, "factor_name": str(r.get(factor_col, ""))}
                    for key in [
                        "nan_ratio",
                        "nan_count",
                        "total_count",
                        "coverage_ratio",
                        "first_non_nan_date",
                        "last_non_nan_date",
                    ]:
                        if key in cols:
                            item[key] = r.get(key)
                    rows.append(item)
                continue

        payload = _safe_read_json(json_path)
        if not isinstance(payload, dict):
            continue
        by_factor = payload.get("by_factor")
        if not isinstance(by_factor, dict):
            continue
        for factor_name, metrics in by_factor.items():
            item = {"report_generated_at": generated_at, "factor_name": str(factor_name)}
            if isinstance(metrics, dict):
                item.update(metrics)
            rows.append(item)

    if not rows:
        return pd.DataFrame(columns=["factor_name"])
    out = pd.DataFrame(rows)
    for c in ["nan_ratio", "coverage_ratio"]:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    out = out.sort_values(["report_generated_at", "factor_name"], ascending=[False, True], na_position="last")
    return out.reset_index(drop=True)


def build_factor_correlation_matrix(
    *,
    records: list[dict[str, Any]],
    artifacts_by_id: dict[str, dict[str, pd.DataFrame]],
    strict_context: bool = True,
) -> pd.DataFrame:
    if strict_context:
        contexts = {
            (
                str(r.get("label_name", "")),
                str(r.get("start_date", "")),
                str(r.get("end_date", "")),
                int(r.get("n_quantiles", 0) or 0),
                str(r.get("preprocessing_hash", "")),
            )
            for r in records
            if isinstance(r, dict)
        }
        if len(contexts) > 1:
            return pd.DataFrame()

    wide: pd.DataFrame | None = None
    used_cols: set[str] = set()
    for rec in records:
        rid = str(rec.get("result_id", ""))
        factor = str(rec.get("factor_name", ""))
        if not rid or not factor:
            continue
        artifacts = artifacts_by_id.get(rid, {})
        if not isinstance(artifacts, dict):
            continue
        daily_ic = artifacts.get("daily_ic", pd.DataFrame())
        if daily_ic.empty or not {"trade_date", "ic"}.issubset(set(daily_ic.columns)):
            continue
        s = daily_ic[["trade_date", "ic"]].copy()
        s["trade_date"] = pd.to_datetime(s["trade_date"], errors="coerce")
        s["ic"] = pd.to_numeric(s["ic"], errors="coerce")
        s = s.dropna(subset=["trade_date"])
        col = factor
        if col in used_cols:
            col = f"{factor}_{rid[:6]}"
        used_cols.add(col)
        s = s.rename(columns={"ic": col})
        wide = s if wide is None else wide.merge(s, on="trade_date", how="outer")
    if wide is None or len(wide.columns) <= 2:
        return pd.DataFrame()
    metric_cols = [c for c in wide.columns if c != "trade_date"]
    min_periods = max(2, min(10, int(wide.shape[0] / 2)))
    corr = wide[metric_cols].corr(method="pearson", min_periods=min_periods)
    return corr
