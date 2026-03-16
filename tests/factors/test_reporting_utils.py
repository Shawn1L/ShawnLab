from __future__ import annotations

import json
from pathlib import Path

from qfrf.factors.reporting import render_range_report_markdown, write_range_reports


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
