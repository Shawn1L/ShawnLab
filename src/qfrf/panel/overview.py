from __future__ import annotations

from typing import Any

import pandas as pd

SORTABLE_METRICS = [
    "ic_ir",
    "mean_ic",
    "spread_ir",
    "monotonicity_score",
    "avg_daily_coverage",
]


def build_overview_dataframe(rows: list[dict[str, Any]]) -> pd.DataFrame:
    data: list[dict[str, Any]] = []
    for r in rows:
        m = r.get("summary_metrics", {})
        data.append(
            {
                "result_id": r.get("result_id"),
                "factor_name": r.get("factor_name"),
                "label_name": r.get("label_name"),
                "start_date": r.get("start_date"),
                "end_date": r.get("end_date"),
                "n_quantiles": r.get("n_quantiles"),
                "generated_at": r.get("generated_at"),
                "ic_ir": m.get("ic_ir"),
                "mean_ic": m.get("mean_ic"),
                "spread_ir": m.get("spread_ir"),
                "monotonicity_score": m.get("monotonicity_score"),
                "avg_daily_coverage": m.get("avg_daily_coverage"),
                "coverage_days": m.get("coverage_days"),
                "valid_days": m.get("valid_days"),
            }
        )
    return pd.DataFrame(data)


def filter_and_sort_overview(
    df: pd.DataFrame,
    *,
    sort_by: str = "ic_ir",
    factor_names: list[str] | None = None,
    label_names: list[str] | None = None,
    quantiles: list[int] | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
    min_coverage: float | None = None,
    min_valid_days: int | None = None,
    low_coverage_mode: str = "gray",
) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    out = df.copy()
    out["start_ts"] = pd.to_datetime(out["start_date"], errors="coerce")
    out["end_ts"] = pd.to_datetime(out["end_date"], errors="coerce")
    out["avg_daily_coverage"] = pd.to_numeric(out["avg_daily_coverage"], errors="coerce")
    out["valid_days"] = pd.to_numeric(out["valid_days"], errors="coerce")
    out["n_quantiles"] = pd.to_numeric(out["n_quantiles"], errors="coerce")

    if factor_names:
        out = out[out["factor_name"].astype(str).isin([str(x) for x in factor_names])]
    if label_names:
        out = out[out["label_name"].astype(str).isin([str(x) for x in label_names])]
    if quantiles:
        qset = {int(x) for x in quantiles}
        out = out[out["n_quantiles"].fillna(-1).astype(int).isin(qset)]
    if date_start:
        start_ts = pd.to_datetime(date_start, errors="coerce")
        if pd.notna(start_ts):
            out = out[out["end_ts"] >= start_ts]
    if date_end:
        end_ts = pd.to_datetime(date_end, errors="coerce")
        if pd.notna(end_ts):
            out = out[out["start_ts"] <= end_ts]
    if min_valid_days is not None:
        out = out[out["valid_days"].fillna(-1).astype(int) >= int(min_valid_days)]

    cov = out["avg_daily_coverage"].fillna(-1.0)
    cov_th = float(min_coverage) if min_coverage is not None else 0.8
    out["low_coverage"] = cov < cov_th
    if low_coverage_mode == "hide":
        out = out[~out["low_coverage"]]
    elif low_coverage_mode == "only_low":
        out = out[out["low_coverage"]]

    key = sort_by if sort_by in SORTABLE_METRICS else "ic_ir"
    out = out.sort_values([key, "generated_at"], ascending=[False, False]).reset_index(drop=True)
    return out


def build_overview_chart_data(df: pd.DataFrame, *, sort_by: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return pd.DataFrame(columns=["factor_name", "score"]), pd.DataFrame(columns=["avg_daily_coverage", "ic_ir"])

    key = sort_by if sort_by in SORTABLE_METRICS else "ic_ir"
    chart_base = df.copy()
    chart_base[key] = pd.to_numeric(chart_base[key], errors="coerce")
    factor_bar = (
        chart_base.groupby("factor_name", dropna=True)[key]
        .mean()
        .sort_values(ascending=False)
        .head(12)
        .rename("score")
        .reset_index()
    )

    scatter = chart_base.copy()
    scatter["avg_daily_coverage"] = pd.to_numeric(scatter["avg_daily_coverage"], errors="coerce")
    scatter["ic_ir"] = pd.to_numeric(scatter["ic_ir"], errors="coerce")
    scatter = scatter[["result_id", "factor_name", "label_name", "avg_daily_coverage", "ic_ir"]].dropna(
        subset=["avg_daily_coverage", "ic_ir"]
    )
    return factor_bar, scatter
