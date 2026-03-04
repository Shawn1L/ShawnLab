from __future__ import annotations

from conftest import pick_sample, read_partition


def test_schema_consistency(daily_root):
    part_dirs = sorted([p for p in daily_root.glob("date=*") if p.is_dir()])
    assert part_dirs, "daily_by_date is empty"

    sampled = pick_sample(part_dirs, n=15, seed=1)
    base_cols = None
    core_cols = {"date", "symbol", "open", "high", "low", "close", "volume", "amount"}

    for part in sampled:
        df = read_partition(part)
        assert not df.empty, f"empty partition: {part}"
        cols = set(df.columns)
        assert core_cols.issubset(cols), f"missing core cols in {part.name}"
        if base_cols is None:
            base_cols = cols
        else:
            assert cols == base_cols, f"schema mismatch in {part.name}"

