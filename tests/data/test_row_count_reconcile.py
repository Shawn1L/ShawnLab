from __future__ import annotations


def test_row_count_reconcile(processed_dir, reconcile):
    path = processed_dir / "reconcile.json"
    assert path.exists(), "reconcile.json missing"
    assert "stats" in reconcile, "reconcile.stats missing"

    stats = reconcile["stats"]
    for key in ["input_rows", "output_rows", "dropped_bad_rows", "duplicated_rows"]:
        assert key in stats, f"missing {key} in reconcile.stats"

    lhs = int(stats["output_rows"])
    rhs = int(stats["input_rows"]) - int(stats["dropped_bad_rows"]) - int(stats["duplicated_rows"])
    assert lhs == rhs, f"row reconcile mismatch: output={lhs}, expected={rhs}"

