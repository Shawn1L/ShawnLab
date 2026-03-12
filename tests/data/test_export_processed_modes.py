from __future__ import annotations

from pathlib import Path

from qfrf.data.export_processed_from_mysql import (
    _existing_calendar_dates,
    _existing_daily_dates,
    _max_date,
    _resolve_effective_start,
)


def test_existing_dates_scan(tmp_path: Path) -> None:
    out_dir = tmp_path / "processed"
    (out_dir / "daily_by_date" / "date=2026-03-10").mkdir(parents=True, exist_ok=True)
    (out_dir / "universe").mkdir(parents=True, exist_ok=True)
    (out_dir / "universe" / "date=2026-03-09.parquet").write_bytes(b"")

    daily_dates = _existing_daily_dates(out_dir)
    assert daily_dates == ["2026-03-10"]

    calendar_dates = _existing_calendar_dates(out_dir)
    assert calendar_dates == ["2026-03-09", "2026-03-10"]


def test_resolve_effective_start_incremental_uses_next_day() -> None:
    assert _resolve_effective_start("incremental", None, "2026-03-10") == "2026-03-11"


def test_resolve_effective_start_full_ignores_existing() -> None:
    assert _resolve_effective_start("full", None, "2026-03-10") is None


def test_resolve_effective_start_respects_explicit_start() -> None:
    assert _resolve_effective_start("incremental", "2026-03-01 00:00:00", "2026-03-10") == "2026-03-01"


def test_max_date_empty() -> None:
    assert _max_date([]) is None

