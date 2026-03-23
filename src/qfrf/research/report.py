from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from qfrf.research.types import FactorEvaluationResult


def render_report_markdown(
    *,
    factor_name: str,
    label_name: str,
    start: str,
    end: str,
    summary: dict[str, object],
) -> str:
    lines = [
        "# Factor Evaluation Report",
        "",
        f"Factor: {factor_name}",
        f"Label: {label_name}",
        f"Date Range: {start} ~ {end}",
        "",
        "## 1. IC Summary",
        f"- Mean IC: {summary.get('mean_ic')}",
        f"- IC IR: {summary.get('ic_ir')}",
        f"- Positive IC Ratio: {summary.get('positive_ic_ratio')}",
        f"- Mean RankIC: {summary.get('mean_rank_ic')}",
        f"- RankIC IR: {summary.get('rank_ic_ir')}",
        f"- Positive RankIC Ratio: {summary.get('positive_rank_ic_ratio')}",
        "",
        "## 2. Quantile Summary",
        f"- Monotonicity Score: {summary.get('monotonicity_score')}",
        f"- Spread Mean: {summary.get('spread_mean')}",
        f"- Spread IR: {summary.get('spread_ir')}",
        f"- Spread Positive Ratio: {summary.get('spread_positive_ratio')}",
        "",
        "## 3. Coverage",
        f"- Average Daily Coverage: {summary.get('avg_daily_coverage')}",
        f"- Minimum Daily Coverage: {summary.get('min_daily_coverage')}",
        f"- Coverage Days: {summary.get('coverage_days')}",
        f"- IC Valid Days: {summary.get('ic_valid_days', summary.get('valid_days'))}",
        f"- Spread Unavailable Days: {summary.get('spread_unavailable_days')}",
    ]
    return "\n".join(lines) + "\n"


def _to_json_text(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def write_evaluation_artifacts(
    *,
    result: FactorEvaluationResult,
    start: str,
    end: str,
    out_dir: str | Path,
) -> Path:
    root = Path(out_dir)
    root.mkdir(parents=True, exist_ok=True)

    result.daily_ic.to_parquet(root / "daily_ic.parquet", index=False)
    result.rolling_ic.to_parquet(root / "rolling_ic.parquet", index=False)
    result.daily_quantile_returns.to_parquet(root / "daily_quantile_returns.parquet", index=False)
    result.daily_spread.to_parquet(root / "daily_spread.parquet", index=False)
    result.factor_distribution.to_parquet(root / "factor_distribution.parquet", index=False)
    if result.daily_load_stats is not None and not result.daily_load_stats.empty:
        result.daily_load_stats.to_parquet(root / "daily_load_stats.parquet", index=False)
    report_md = render_report_markdown(
        factor_name=result.factor_name,
        label_name=result.label_name,
        start=start,
        end=end,
        summary=result.summary,
    )
    (root / "report.md").write_text(report_md, encoding="utf-8")
    (root / "summary.json").write_text(_to_json_text(result.summary), encoding="utf-8")
    (root / "done.marker").write_text(
        _to_json_text({"status": "done", "generated_at_utc": pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}),
        encoding="utf-8",
    )
    return root
