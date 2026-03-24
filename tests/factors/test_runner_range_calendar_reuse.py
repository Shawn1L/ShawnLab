from __future__ import annotations

from pathlib import Path
import shutil
import uuid

import pandas as pd

from qfrf.factors.runner import build_factors_for_range


def test_build_factors_for_range_reuses_calendar(monkeypatch):
    calendar = [pd.Timestamp("2025-01-02"), pd.Timestamp("2025-01-03")]
    captured: dict[str, object] = {}
    out_dir = Path("artifacts") / f"test_runner_range_calendar_reuse_{uuid.uuid4().hex}"

    def _fake_get_calendar(start, end):
        return list(calendar)

    def _fake_build_factors_for_date(*, trade_date, factor_names, out_dir, calendar=None, **kwargs):
        captured[str(trade_date)] = calendar
        p = Path(out_dir) / f"date={trade_date}" / "part-00000.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"trade_date": [trade_date], "ts_code": ["x"], "ret_1": [0.0]}).to_parquet(p, index=False)
        return pd.DataFrame({"trade_date": [trade_date], "ts_code": ["x"], "ret_1": [0.0]})

    monkeypatch.setattr("qfrf.factors.runner.get_calendar", _fake_get_calendar)
    monkeypatch.setattr("qfrf.factors.runner.build_factors_for_date", _fake_build_factors_for_date)

    try:
        out = build_factors_for_range(
            start="2025-01-02",
            end="2025-01-03",
            factor_names=["ret_1"],
            out_dir=out_dir,
            overwrite=True,
        )

        assert out["built"] == 2
        assert captured["2025-01-02"] == calendar
        assert captured["2025-01-03"] == calendar
        assert id(captured["2025-01-02"]) == id(captured["2025-01-03"])
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
