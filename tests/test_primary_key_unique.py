from __future__ import annotations

from conftest import pick_sample, read_partition


def test_primary_key_unique(daily_root):
    part_dirs = sorted([p for p in daily_root.glob("date=*") if p.is_dir()])
    assert part_dirs, "no date partitions"

    for part in pick_sample(part_dirs, n=20, seed=2):
        df = read_partition(part)
        assert not df.empty
        dup = int(df.duplicated(subset=["date", "symbol"]).sum())
        assert dup == 0, f"duplicate (date,symbol) in {part.name}: {dup}"

