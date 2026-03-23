from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso_utc(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    except Exception:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _stable_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _task_signature(task_type: str, params: dict[str, Any]) -> str:
    raw = f"{str(task_type)}|{_stable_json(params)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _tail_lines(path: Path, max_lines: int = 200) -> str:
    if not path.exists():
        return ""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return ""
    return "\n".join(lines[-max(1, int(max_lines)) :])


_TASK_REQUIRED_FILES: dict[str, tuple[str, ...]] = {
    "single_eval": (
        "done.marker",
        "summary.json",
        "daily_ic.parquet",
        "rolling_ic.parquet",
        "daily_quantile_returns.parquet",
        "daily_spread.parquet",
        "factor_distribution.parquet",
        "report.md",
    ),
    "topk_backtest": (
        "done.marker",
        "summary.json",
        "equity_curve.parquet",
        "trades.parquet",
        "positions.parquet",
    ),
}


class TaskCenter:
    def __init__(
        self,
        *,
        store_dir: str | Path,
        max_concurrent: int = 2,
        spawn_process: Callable[..., subprocess.Popen[Any]] | None = None,
        now_iso: Callable[[], str] | None = None,
    ) -> None:
        self.store_dir = Path(store_dir)
        self.logs_dir = self.store_dir / "logs"
        self.index_path = self.store_dir / "tasks.json"
        self.max_concurrent = max(1, int(max_concurrent))
        self._spawn_process = spawn_process or subprocess.Popen
        self._now_iso = now_iso or _utc_now_iso
        self._procs: dict[str, subprocess.Popen[Any]] = {}
        self._records = self._load_records()
        # Process handles are not recoverable across app restarts.
        changed = False
        for rec in self._records:
            if str(rec.get("status", "")) == "running":
                artifact_ready = self._is_artifact_ready_for_recovery(rec)
                if artifact_ready:
                    rec["status"] = "success"
                    if not str(rec.get("ended_at", "")).strip():
                        rec["ended_at"] = self._now_iso()
                    rec["error"] = ""
                else:
                    rec["status"] = "interrupted"
                    if not str(rec.get("ended_at", "")).strip():
                        rec["ended_at"] = self._now_iso()
                    rec["error"] = "app_restarted_process_lost"
                changed = True
        if changed:
            self._save()

    def _required_artifacts_exist(self, rec: dict[str, Any]) -> bool:
        artifact_path = str(rec.get("artifact_path", "")).strip()
        if not artifact_path:
            return True
        p = Path(artifact_path)
        if not p.exists():
            return False
        required = _TASK_REQUIRED_FILES.get(str(rec.get("task_type", "")))
        if not required:
            return True
        root = p.parent
        return all((root / name).exists() for name in required)

    def _is_artifact_ready_for_recovery(self, rec: dict[str, Any]) -> bool:
        if not self._required_artifacts_exist(rec):
            return False
        artifact_path = str(rec.get("artifact_path", "")).strip()
        if not artifact_path:
            return True
        # Avoid false positives when a rerun reuses an old artifact path:
        # only treat as recovered success if artifact mtime is not older
        # than this task's own start/create timestamp.
        started = _parse_iso_utc(rec.get("started_at"))
        created = _parse_iso_utc(rec.get("created_at"))
        ref_ts = started or created
        try:
            artifact_mtime = datetime.fromtimestamp(Path(artifact_path).stat().st_mtime, tz=UTC)
        except Exception:
            return False
        if ref_ts is None:
            return True
        return artifact_mtime >= ref_ts

    def _load_records(self) -> list[dict[str, Any]]:
        if not self.index_path.exists():
            return []
        try:
            payload = json.loads(self.index_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        rows = payload.get("tasks", [])
        if not isinstance(rows, list):
            return []
        out: list[dict[str, Any]] = []
        for r in rows:
            if isinstance(r, dict) and str(r.get("task_id", "")):
                out.append(r)
        return out

    def _save(self) -> None:
        self.store_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        payload = {"updated_at_utc": self._now_iso(), "tasks": self._records}
        tmp = self.store_dir / f"{self.index_path.stem}.{uuid.uuid4().hex}.tmp"
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        last_exc: Exception | None = None
        for _ in range(5):
            try:
                tmp.replace(self.index_path)
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(0.02)
            except FileNotFoundError as exc:
                last_exc = exc
                time.sleep(0.01)
        if last_exc is not None:
            raise last_exc

    def set_max_concurrent(self, value: int) -> None:
        self.max_concurrent = max(1, int(value))

    def _find_by_signature(self, signature: str) -> tuple[dict[str, Any] | None, str | None]:
        dirty = False
        for rec in self._records:
            if str(rec.get("signature", "")) != str(signature):
                continue
            status = str(rec.get("status", ""))
            if status == "running":
                return rec, "running"
            if status == "success":
                if not self._required_artifacts_exist(rec):
                    rec["status"] = "failed"
                    rec["error"] = "artifact_missing_after_success"
                    if not str(rec.get("ended_at", "")).strip():
                        rec["ended_at"] = self._now_iso()
                    dirty = True
                    continue
                return rec, "success"
        if dirty:
            self._save()
        return None, None

    def _create_task_record(
        self,
        *,
        task_type: str,
        params: dict[str, Any],
        command: list[str],
        artifact_path: str = "",
        retry_of: str = "",
        retry_count: int = 0,
    ) -> dict[str, Any]:
        task_id = uuid.uuid4().hex[:12]
        log_path = self.logs_dir / f"{task_id}.log"
        rec: dict[str, Any] = {
            "task_id": task_id,
            "task_type": str(task_type),
            "status": "queued",
            "signature": _task_signature(str(task_type), params),
            "params": params,
            "command": [str(x) for x in command],
            "artifact_path": str(artifact_path),
            "created_at": self._now_iso(),
            "started_at": "",
            "ended_at": "",
            "pid": None,
            "exit_code": None,
            "error": "",
            "retry_of": str(retry_of),
            "retry_count": int(retry_count),
            "dedup_hits": 0,
            "log_path": str(log_path.resolve()),
        }
        self._records.append(rec)
        self._save()
        return rec

    def submit_task(
        self,
        *,
        task_type: str,
        params: dict[str, Any],
        command: list[str],
        artifact_path: str = "",
        allow_reuse: bool = True,
    ) -> tuple[dict[str, Any], str | None]:
        if bool(allow_reuse):
            signature = _task_signature(str(task_type), params)
            existing, reuse_type = self._find_by_signature(signature)
            if existing is not None and reuse_type is not None:
                existing["dedup_hits"] = int(existing.get("dedup_hits", 0) or 0) + 1
                self._save()
                return existing, reuse_type

        rec = self._create_task_record(
            task_type=task_type,
            params=params,
            command=command,
            artifact_path=artifact_path,
        )
        return rec, None

    def retry_task(self, task_id: str) -> dict[str, Any] | None:
        base = self.get_task(task_id)
        if not isinstance(base, dict):
            return None
        rec = self._create_task_record(
            task_type=str(base.get("task_type", "")),
            params=dict(base.get("params", {}) if isinstance(base.get("params"), dict) else {}),
            command=[str(x) for x in base.get("command", [])],
            artifact_path=str(base.get("artifact_path", "")),
            retry_of=str(base.get("task_id", "")),
            retry_count=int(base.get("retry_count", 0) or 0) + 1,
        )
        return rec

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        tid = str(task_id)
        for rec in self._records:
            if str(rec.get("task_id", "")) == tid:
                return rec
        return None

    def list_tasks(self) -> list[dict[str, Any]]:
        return sorted(self._records, key=lambda x: str(x.get("created_at", "")), reverse=True)

    def read_task_log(self, task_id: str, *, max_lines: int = 200) -> str:
        rec = self.get_task(task_id)
        if not isinstance(rec, dict):
            return ""
        p = Path(str(rec.get("log_path", "")))
        return _tail_lines(p, max_lines=max_lines)

    def _start_task(self, rec: dict[str, Any]) -> None:
        command = [str(x) for x in rec.get("command", [])]
        if not command:
            rec["status"] = "failed"
            rec["ended_at"] = self._now_iso()
            rec["error"] = "empty_command"
            return
        log_path = Path(str(rec.get("log_path", "")))
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_file = open(log_path, "a", encoding="utf-8")
        try:
            proc = self._spawn_process(
                command,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                cwd=str(Path(__file__).resolve().parents[3]),
            )
        except Exception as exc:
            log_file.close()
            rec["status"] = "failed"
            rec["ended_at"] = self._now_iso()
            rec["error"] = f"spawn_failed:{exc}"
            return
        rec["status"] = "running"
        rec["started_at"] = self._now_iso()
        rec["pid"] = int(proc.pid) if getattr(proc, "pid", None) is not None else None
        rec["error"] = ""
        self._procs[str(rec.get("task_id", ""))] = proc
        log_file.close()

    def tick(self) -> None:
        # finalize finished
        for rec in self._records:
            if str(rec.get("status", "")) != "running":
                continue
            tid = str(rec.get("task_id", ""))
            proc = self._procs.get(tid)
            if proc is None:
                continue
            exit_code = proc.poll()
            if exit_code is None:
                continue
            rec["ended_at"] = self._now_iso()
            rec["exit_code"] = int(exit_code)
            if int(exit_code) == 0:
                if not self._required_artifacts_exist(rec):
                    rec["status"] = "failed"
                    rec["error"] = "artifact_not_found_after_success_exit"
                else:
                    rec["status"] = "success"
            else:
                rec["status"] = "failed"
                rec["error"] = f"exit_code={int(exit_code)}"
            del self._procs[tid]

        # schedule queued
        running_count = sum(1 for r in self._records if str(r.get("status", "")) == "running")
        if running_count < self.max_concurrent:
            for rec in self._records:
                if running_count >= self.max_concurrent:
                    break
                if str(rec.get("status", "")) != "queued":
                    continue
                self._start_task(rec)
                if str(rec.get("status", "")) == "running":
                    running_count += 1
        self._save()
