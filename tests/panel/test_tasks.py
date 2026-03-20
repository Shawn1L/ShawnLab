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


def test_task_center_queue_run_and_dedup():
    spawned: list[list[str]] = []
    procs = [_FakeProc(pid=101, polls=[None, 0])]

    def _spawn(cmd, stdout=None, stderr=None, cwd=None):
        spawned.append([str(x) for x in cmd])
        return procs.pop(0)

    root = Path("artifacts") / f"test_panel_tasks_{uuid.uuid4().hex}"
    try:
        summary_path = root / "a" / "summary.json"
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text("{}", encoding="utf-8")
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
