from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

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


def collect_factor_nan_coverage_report(
    start: str,
    end: str,
    factors_dir: str | Path,
    factor_columns: Iterable[str] | None = None,
    *,
    stable_null_ratio_threshold: float = 0.05,
    stable_consecutive_dates: int = 20,
) -> dict[str, object]:
    start_str = _to_date_str(start)
    end_str = _to_date_str(end)
    calendar = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in get_calendar(start=start_str, end=end_str)]

    per_date: list[dict[str, object]] = []
    requested_columns = [str(c) for c in factor_columns] if factor_columns is not None else None
    discovered_columns: list[str] = []

    for date_str in calendar:
        try:
            df = load_factor_cross_section(trade_date=date_str, out_dir=factors_dir, columns=requested_columns)
        except FileNotFoundError:
            per_date.append({"trade_date": date_str, "rows": 0, "available": False, "null_ratio": {}})
            continue

        cols = requested_columns if requested_columns is not None else [c for c in df.columns if c not in {"trade_date", "ts_code"}]
        if requested_columns is None:
            for c in cols:
                if c not in discovered_columns:
                    discovered_columns.append(c)

        null_ratio = {}
        rows = len(df)
        for col in cols:
            if col not in df.columns:
                null_ratio[col] = 1.0
                continue
            null_ratio[col] = float(pd.to_numeric(df[col], errors="coerce").isna().mean()) if rows > 0 else 1.0
        per_date.append({"trade_date": date_str, "rows": rows, "available": True, "null_ratio": null_ratio})

    cols = requested_columns if requested_columns is not None else discovered_columns
    by_factor: dict[str, dict[str, object]] = {}
    for col in cols:
        factor_dates = []
        for item in per_date:
            ratio = item["null_ratio"].get(col)
            if ratio is None:
                continue
            factor_dates.append((item["trade_date"], float(ratio), int(item["rows"])))

        first_present_date = next((d for d, _, rows in factor_dates if rows > 0), None)
        first_non_nan_date = next((d for d, ratio, rows in factor_dates if rows > 0 and ratio < 1.0), None)

        stable_start = None
        consec = 0
        for d, ratio, rows in factor_dates:
            ok = rows > 0 and ratio <= float(stable_null_ratio_threshold)
            consec = consec + 1 if ok else 0
            if consec >= int(stable_consecutive_dates):
                stable_start = factor_dates[factor_dates.index((d, ratio, rows)) - int(stable_consecutive_dates) + 1][0]
                break

        by_factor[col] = {
            "first_present_date": first_present_date,
            "first_non_nan_date": first_non_nan_date,
            "stable_available_date": stable_start,
            "stable_null_ratio_threshold": float(stable_null_ratio_threshold),
            "stable_consecutive_dates": int(stable_consecutive_dates),
        }

    return {
        "summary": {
            "start": start_str,
            "end": end_str,
            "calendar_dates": len(calendar),
            "factor_count": len(cols),
            "stable_null_ratio_threshold": float(stable_null_ratio_threshold),
            "stable_consecutive_dates": int(stable_consecutive_dates),
        },
        "factors": by_factor,
        "per_date": per_date,
    }
