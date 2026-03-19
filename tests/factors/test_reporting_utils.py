from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from qfrf.factors.reporting import collect_factor_nan_coverage_report, render_range_report_markdown, write_range_reports


def test_render_and_write_range_reports():
    base = Path("artifacts/reports")
    base.mkdir(parents=True, exist_ok=True)
    report = {
        "summary": {
            "start": "2025-01-01",
            "end": "2025-01-03",
            "total_calendar_dates": 3,
            "validated_dates": 2,
            "missing_dates": ["2025-01-02"],
            "warning_dates": 1,
        },
        "per_date": [
            {"trade_date": "2025-01-01", "rows": 100, "warnings": []},
            {"trade_date": "2025-01-03", "rows": 90, "warnings": ["x"]},
        ],
    }

    md = render_range_report_markdown(report)
    assert "Factor Range Validation Report" in md
    assert "2025-01-02" in md

    out_json = base / "x_test_reporting_utils.json"
    out_md = base / "x_test_reporting_utils.md"
    j, m = write_range_reports(report, out_json=out_json, out_md=out_md)
    assert j.exists()
    assert m.exists()
    parsed = json.loads(j.read_text(encoding="utf-8"))
    assert parsed["summary"]["validated_dates"] == 2

    j.unlink(missing_ok=True)
    m.unlink(missing_ok=True)


def test_collect_factor_nan_coverage_report():
    base = Path("artifacts/reports/test_nan_coverage")
    for date_str, vals in {
        "2025-01-01": {"ret_5": [None, None], "ret_120": [None, None]},
        "2025-01-02": {"ret_5": [0.1, 0.2], "ret_120": [None, None]},
        "2025-01-03": {"ret_5": [0.2, 0.3], "ret_120": [0.5, 0.6]},
        "2025-01-06": {"ret_5": [0.3, 0.4], "ret_120": [0.7, 0.8]},
    }.items():
        part = base / f"date={date_str}" / "part-00000.parquet"
        part.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(
            {
                "trade_date": [date_str, date_str],
                "ts_code": ["a", "b"],
                "ret_5": vals["ret_5"],
                "ret_120": vals["ret_120"],
            }
        ).to_parquet(part, index=False)

    try:
        report = collect_factor_nan_coverage_report(
            start="2025-01-01",
            end="2025-01-06",
            factors_dir=base,
            factor_columns=["ret_5", "ret_120"],
            stable_null_ratio_threshold=0.0,
            stable_consecutive_dates=2,
        )
        assert report["factors"]["ret_5"]["first_non_nan_date"] == "2025-01-02"
        assert report["factors"]["ret_5"]["stable_available_date"] == "2025-01-02"
        assert report["factors"]["ret_120"]["first_non_nan_date"] == "2025-01-03"
        assert report["factors"]["ret_120"]["stable_available_date"] == "2025-01-03"
    finally:
        for p in sorted(base.rglob("*"), reverse=True):
            if p.is_file():
                p.unlink(missing_ok=True)
            elif p.is_dir():
                p.rmdir()
