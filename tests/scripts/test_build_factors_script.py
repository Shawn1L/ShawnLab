from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

import pandas as pd


def _load_build_factors_module():
    script_path = Path("scripts/build_factors.py").resolve()
    module_name = f"test_build_factors_script_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_merge_existing_disables_chunk_writer(monkeypatch):
    module = _load_build_factors_module()
    captured = {}

    monkeypatch.setattr(module, "get_calendar", lambda start, end: [pd.Timestamp("2025-01-02")])
    monkeypatch.setattr(module, "_write_factor_catalog", lambda out_dir, factor_names: Path(out_dir) / "_catalog.json")

    class _FakeCheckpoint:
        def __init__(self, *args, **kwargs):
            pass

        def done_set(self, kind="daily"):
            return set()

        def flush(self, force: bool = False):
            return None

    monkeypatch.setattr(module, "CheckpointStore", _FakeCheckpoint)

    def _fake_execute_date_batch(**kwargs):
        captured["run_chunk"] = kwargs.get("run_chunk")
        captured["chunk_size"] = kwargs.get("chunk_size")
        return {"total": 1, "done": 1, "built": 1, "skipped": 0, "resumed": 0, "failed": 0, "failed_dates": []}

    monkeypatch.setattr(module, "execute_date_batch", _fake_execute_date_batch)
    monkeypatch.setattr(module, "build_factors_for_date", lambda **kwargs: pd.DataFrame())

    argv = [
        "build_factors.py",
        "--start",
        "2025-01-02",
        "--end",
        "2025-01-02",
        "--factors",
        "ret_5",
        "--out-dir",
        "artifacts/test_build_factors_script",
        "--chunk-size",
        "20",
        "--merge-existing",
        "--no-checkpoint",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    module.main()

    assert captured["chunk_size"] == 20
    assert captured["run_chunk"] is None


def test_min_history_defaults_to_one(monkeypatch):
    module = _load_build_factors_module()
    captured = {}

    monkeypatch.setattr(module, "get_calendar", lambda start, end: [pd.Timestamp("2025-01-02")])
    monkeypatch.setattr(module, "_write_factor_catalog", lambda out_dir, factor_names: Path(out_dir) / "_catalog.json")

    def _fake_build_factors_for_date(**kwargs):
        captured["min_history"] = kwargs["min_history"]
        return pd.DataFrame({"trade_date": [pd.Timestamp("2025-01-02")], "ts_code": ["a"], "ret_120": [0.1]})

    monkeypatch.setattr(module, "build_factors_for_date", _fake_build_factors_for_date)

    argv = [
        "build_factors.py",
        "--date",
        "2025-01-02",
        "--factors",
        "ret_120",
        "--out-dir",
        "artifacts/test_build_factors_script",
    ]
    monkeypatch.setattr(sys, "argv", argv)

    module.main()
    assert captured["min_history"] == 1
