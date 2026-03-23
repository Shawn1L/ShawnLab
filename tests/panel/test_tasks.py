from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from qfrf.panel.tasks import TaskCenter


class _FakeProc:
    def __init__(self, *, pid: int, polls: list[int | None]):
        self.pid = pid
        self._polls = list(polls)

    def poll(self):
        if self._polls:
            return self._polls.pop(0)
        return 0


def _create_single_eval_artifacts(root: Path) -> Path:
    artifact = root / "a" / "done.marker"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    (artifact.parent / "summary.json").write_text("{}", encoding="utf-8")
    (artifact.parent / "daily_ic.parquet").write_text("x", encoding="utf-8")
    (artifact.parent / "rolling_ic.parquet").write_text("x", encoding="utf-8")
    (artifact.parent / "daily_quantile_returns.parquet").write_text("x", encoding="utf-8")
    (artifact.parent / "daily_spread.parquet").write_text("x", encoding="utf-8")
    (artifact.parent / "factor_distribution.parquet").write_text("x", encoding="utf-8")
    (artifact.parent / "report.md").write_text("# report", encoding="utf-8")
    artifact.write_text("done", encoding="utf-8")
    return artifact


def test_task_center_queue_run_and_dedup():
    spawned: list[list[str]] = []
    procs = [_FakeProc(pid=101, polls=[None, 0])]

    def _spawn(cmd, stdout=None, stderr=None, cwd=None):
        spawned.append([str(x) for x in cmd])
        return procs.pop(0)

    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        summary_path = _create_single_eval_artifacts(root)
        center = TaskCenter(store_dir=root / "panel" / "task_center", max_concurrent=1, spawn_process=_spawn)
        task, reused = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(summary_path.resolve()),
        )
        assert reused is None
        center.tick()
        assert center.get_task(str(task["task_id"]))["status"] == "running"
        task2, reused2 = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(summary_path.resolve()),
        )
        assert reused2 == "running"
        assert str(task2["task_id"]) == str(task["task_id"])
        center.tick()
        center.tick()
        assert center.get_task(str(task["task_id"]))["status"] == "success"
        task3, reused3 = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(summary_path.resolve()),
        )
        assert reused3 == "success"
        assert str(task3["task_id"]) == str(task["task_id"])
        assert len(spawned) == 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_retry_and_restore_history():
    procs = [_FakeProc(pid=201, polls=[1]), _FakeProc(pid=202, polls=[0])]

    def _spawn(cmd, stdout=None, stderr=None, cwd=None):
        return procs.pop(0)

    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        ok_artifact = root / "a" / "report.json"
        ok_artifact.parent.mkdir(parents=True, exist_ok=True)
        ok_artifact.write_text("{}", encoding="utf-8")
        center = TaskCenter(store_dir=store, max_concurrent=1, spawn_process=_spawn)
        task, _ = center.submit_task(
            task_type="coverage_report",
            params={"start": "2025-01-01", "end": "2025-01-31"},
            command=["python", "scripts/audit/factor_nan_coverage_report.py"],
            artifact_path=str(ok_artifact.resolve()),
        )
        center.tick()
        center.tick()
        failed = center.get_task(str(task["task_id"]))
        assert failed["status"] == "failed"
        retried = center.retry_task(str(task["task_id"]))
        assert retried is not None
        assert str(retried["task_id"]) != str(task["task_id"])
        assert str(retried["retry_of"]) == str(task["task_id"])
        assert str(center.get_task(str(task["task_id"]))["retry_of"]) == ""
        center.tick()
        center.tick()
        retried_rec = center.get_task(str(retried["task_id"]))
        assert retried_rec["status"] == "success"
        assert str(retried_rec["retry_of"]) == str(task["task_id"])

        # Reload from disk should preserve history.
        restored = TaskCenter(store_dir=store, max_concurrent=1, spawn_process=_spawn)
        rows = restored.list_tasks()
        assert len(rows) >= 2
        assert any(str(r.get("task_id")) == str(task["task_id"]) for r in rows)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_exit_zero_without_artifact_marks_failed_and_allows_resubmit():
    procs = [_FakeProc(pid=301, polls=[0]), _FakeProc(pid=302, polls=[None])]
    spawned: list[list[str]] = []

    def _spawn(cmd, stdout=None, stderr=None, cwd=None):
        spawned.append([str(x) for x in cmd])
        return procs.pop(0)

    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        missing_artifact = root / "a" / "missing_summary.json"
        center = TaskCenter(store_dir=store, max_concurrent=1, spawn_process=_spawn)
        task, reused = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_30", "label": "label_fwd_10"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(missing_artifact.resolve()),
        )
        assert reused is None
        center.tick()
        center.tick()
        rec = center.get_task(str(task["task_id"]))
        assert rec["status"] == "failed"
        assert "artifact_not_found_after_success_exit" in str(rec["error"])

        # Should not be deduped as "success"; a new task must be created.
        task2, reused2 = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_30", "label": "label_fwd_10"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(missing_artifact.resolve()),
        )
        assert reused2 is None
        assert str(task2["task_id"]) != str(task["task_id"])
        center.tick()
        rec2 = center.get_task(str(task2["task_id"]))
        assert rec2["status"] == "running"
        assert len(spawned) == 2
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_submit_without_reuse_creates_new_task():
    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        summary_path = _create_single_eval_artifacts(root)
        center = TaskCenter(store_dir=root / "panel" / "task_center", max_concurrent=1)
        t1, r1 = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(summary_path.resolve()),
        )
        assert r1 is None
        t2, r2 = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(summary_path.resolve()),
            allow_reuse=False,
        )
        assert r2 is None
        assert str(t1["task_id"]) != str(t2["task_id"])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_recovery_marks_running_as_success_when_artifact_exists():
    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        artifact = _create_single_eval_artifacts(root)

        center = TaskCenter(store_dir=store, max_concurrent=1)
        task, _ = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(artifact.resolve()),
        )
        rec = center.get_task(str(task["task_id"]))
        assert isinstance(rec, dict)
        rec["status"] = "running"
        rec["error"] = ""
        rec["ended_at"] = ""
        center._save()  # type: ignore[attr-defined]

        restored = TaskCenter(store_dir=store, max_concurrent=1)
        recovered = restored.get_task(str(task["task_id"]))
        assert isinstance(recovered, dict)
        assert recovered["status"] == "success"
        assert str(recovered.get("error", "")) == ""
        assert str(recovered.get("ended_at", "")) != ""
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_recovery_marks_running_as_interrupted_when_artifact_missing():
    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        missing_artifact = root / "a" / "summary.json"

        center = TaskCenter(store_dir=store, max_concurrent=1)
        task, _ = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(missing_artifact.resolve()),
        )
        rec = center.get_task(str(task["task_id"]))
        assert isinstance(rec, dict)
        rec["status"] = "running"
        rec["error"] = ""
        rec["ended_at"] = ""
        center._save()  # type: ignore[attr-defined]

        restored = TaskCenter(store_dir=store, max_concurrent=1)
        recovered = restored.get_task(str(task["task_id"]))
        assert isinstance(recovered, dict)
        assert recovered["status"] == "interrupted"
        assert recovered["error"] == "app_restarted_process_lost"
        assert str(recovered.get("ended_at", "")) != ""
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_recovery_does_not_reuse_stale_artifact_for_new_running_task():
    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        artifact = _create_single_eval_artifacts(root)

        center = TaskCenter(store_dir=store, max_concurrent=1)
        task, _ = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(artifact.resolve()),
        )
        rec = center.get_task(str(task["task_id"]))
        assert isinstance(rec, dict)
        # Simulate a rerun task record created after existing artifact.
        rec["status"] = "running"
        rec["created_at"] = "2099-01-01T00:00:00Z"
        rec["started_at"] = "2099-01-01T00:00:01Z"
        rec["ended_at"] = ""
        rec["error"] = ""
        center._save()  # type: ignore[attr-defined]

        restored = TaskCenter(store_dir=store, max_concurrent=1)
        recovered = restored.get_task(str(task["task_id"]))
        assert isinstance(recovered, dict)
        assert recovered["status"] == "interrupted"
        assert recovered["error"] == "app_restarted_process_lost"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_task_center_recovery_requires_done_marker_for_single_eval():
    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        store = root / "panel" / "task_center"
        artifact = _create_single_eval_artifacts(root)
        artifact.unlink()

        center = TaskCenter(store_dir=store, max_concurrent=1)
        task, _ = center.submit_task(
            task_type="single_eval",
            params={"factor": "ret_20", "label": "label_fwd_5"},
            command=["python", "scripts/evaluate_factor.py"],
            artifact_path=str(artifact.resolve()),
        )
        rec = center.get_task(str(task["task_id"]))
        assert isinstance(rec, dict)
        rec["status"] = "running"
        rec["error"] = ""
        rec["ended_at"] = ""
        center._save()  # type: ignore[attr-defined]

        restored = TaskCenter(store_dir=store, max_concurrent=1)
        recovered = restored.get_task(str(task["task_id"]))
        assert isinstance(recovered, dict)
        assert recovered["status"] == "interrupted"
        assert recovered["error"] == "app_restarted_process_lost"
    finally:
        shutil.rmtree(root, ignore_errors=True)
