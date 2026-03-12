from __future__ import annotations

from pathlib import Path

from qfrf.data.ingest_raw_to_mysql import CheckpointStore, _checkpoint_signature


def test_checkpoint_roundtrip_and_cleanup(tmp_path: Path) -> None:
    signature = _checkpoint_signature(
        mode="incremental",
        start="2026-03-01",
        end="2026-03-12",
        frequency="d",
        adjustflag="3",
        daily_symbols=None,
        benchmark_symbols=["sh.000001"],
        max_symbols=0,
    )
    path = tmp_path / "ckpt.json"
    ckpt = CheckpointStore(path=path, signature=signature, enabled=True, flush_every=1)

    ckpt.mark_done("daily", "sh.000001")
    ckpt.mark_failed("daily", "sh.000002", "boom")
    ckpt.flush(force=True)

    ckpt2 = CheckpointStore(path=path, signature=signature, enabled=True, flush_every=1)
    assert "sh.000001" in ckpt2.done_set("daily")
    assert "sh.000002" in ckpt2.state.get("daily_failed", {})

    ckpt2.mark_done("daily", "sh.000002")
    ckpt2.flush(force=True)

    ckpt3 = CheckpointStore(path=path, signature=signature, enabled=True, flush_every=1)
    assert "sh.000002" in ckpt3.done_set("daily")
    assert "sh.000002" not in ckpt3.state.get("daily_failed", {})


def test_checkpoint_signature_mismatch_is_ignored(tmp_path: Path) -> None:
    sig1 = _checkpoint_signature(
        mode="incremental",
        start="2026-03-01",
        end="2026-03-12",
        frequency="d",
        adjustflag="3",
        daily_symbols=None,
        benchmark_symbols=None,
        max_symbols=0,
    )
    sig2 = _checkpoint_signature(
        mode="incremental",
        start="2026-03-01",
        end="2026-03-11",
        frequency="d",
        adjustflag="3",
        daily_symbols=None,
        benchmark_symbols=None,
        max_symbols=0,
    )

    path = tmp_path / "ckpt.json"
    CheckpointStore(path=path, signature=sig1, enabled=True, flush_every=1).mark_done("daily", "sh.000001")
    CheckpointStore(path=path, signature=sig1, enabled=True, flush_every=1).flush(force=True)

    ckpt_other = CheckpointStore(path=path, signature=sig2, enabled=True, flush_every=1)
    assert ckpt_other.done_set("daily") == set()

