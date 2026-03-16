from __future__ import annotations

from pathlib import Path
from typing import Sequence

import json
import pandas as pd

from qfrf.data.api import get_calendar
from qfrf.factors.interface import load_factor_cross_section
from qfrf.factors.validators import build_validation_report


def _to_date_str(v: str) -> str:
    ts = pd.to_datetime(v, errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"Invalid date: {v!r}")
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def collect_range_reports(
    start: str,
    end: str,
    factors_dir: str | Path,
    factor_columns: Sequence[str] | None = None,
    *,
    min_daily_count: int | None = None,
    null_ratio_threshold: float = 0.6,
    strict: bool = False,
) -> dict[str, object]:
    start_str = _to_date_str(start)
    end_str = _to_date_str(end)
    calendar = get_calendar(start=start_str, end=end_str)

    per_date: list[dict[str, object]] = []
    missing_dates: list[str] = []
    warning_dates = 0

    for d in calendar:
        date_str = pd.Timestamp(d).strftime("%Y-%m-%d")
        try:
            df = load_factor_cross_section(trade_date=date_str, out_dir=factors_dir, columns=factor_columns)
        except FileNotFoundError:
            missing_dates.append(date_str)
            if strict:
                raise
            continue

        report = build_validation_report(
            df=df,
            factor_columns=factor_columns,
            min_daily_count=min_daily_count,
            null_ratio_threshold=null_ratio_threshold,
        )
        if report["warnings"]:
            warning_dates += 1
        per_date.append(
            {
                "trade_date": date_str,
                "rows": int(len(df)),
                "warnings": report["warnings"],
                "null_ratio": report["null_ratio"],
                "inf_count": report["inf_count"],
                "daily_security_count": report["daily_security_count"],
                "distribution": report["distribution"],
            }
        )

    summary = {
        "start": start_str,
        "end": end_str,
        "total_calendar_dates": len(calendar),
        "validated_dates": len(per_date),
        "missing_dates": missing_dates,
        "warning_dates": warning_dates,
    }
    return {"summary": summary, "per_date": per_date}


def render_range_report_markdown(report: dict[str, object]) -> str:
    summary = report.get("summary", {})
    per_date = report.get("per_date", [])
    lines = [
        "# Factor Range Validation Report",
        "",
        f"- range: {summary.get('start')} to {summary.get('end')}",
        f"- total_calendar_dates: {summary.get('total_calendar_dates')}",
        f"- validated_dates: {summary.get('validated_dates')}",
        f"- missing_dates: {len(summary.get('missing_dates', []))}",
        f"- warning_dates: {summary.get('warning_dates')}",
        "",
        "## Daily Summary",
        "",
        "| trade_date | rows | warnings |",
        "| --- | ---: | ---: |",
    ]
    for item in per_date:
        lines.append(f"| {item['trade_date']} | {item['rows']} | {len(item['warnings'])} |")

    missing_dates = summary.get("missing_dates", [])
    if missing_dates:
        lines.extend(["", "## Missing Dates", ""])
        for d in missing_dates:
            lines.append(f"- {d}")
    return "\n".join(lines) + "\n"


def write_range_reports(
    report: dict[str, object],
    out_json: str | Path,
    out_md: str | Path,
) -> tuple[Path, Path]:
    out_json_path = Path(out_json)
    out_md_path = Path(out_md)
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_md_path.parent.mkdir(parents=True, exist_ok=True)

    out_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    out_md_path.write_text(render_range_report_markdown(report), encoding="utf-8")
    return out_json_path, out_md_path
