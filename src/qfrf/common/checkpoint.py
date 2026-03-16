from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Dict, Set


class CheckpointStore:
    """
    Lightweight JSON checkpoint store for resumable batch jobs.
    """

    def __init__(self, path: Path, signature: Dict[str, object], enabled: bool = True, flush_every: int = 50) -> None:
        self.path = path
        self.signature = signature
        self.enabled = enabled
        self.flush_every = max(1, int(flush_every))
        self._dirty = 0
        self._lock = RLock()
        self.state: Dict[str, object] = {
            "version": 1,
            "signature": signature,
            "daily_done": [],
            "daily_failed": {},
            "updated_at_utc": "",
        }
        if enabled:
            self._load_or_init()

    def _load_or_init(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(payload, dict):
            return
        if payload.get("signature") != self.signature:
            return
        self.state.update(payload)

    @staticmethod
    def _done_key(kind: str) -> str:
        k = str(kind).strip() or "daily"
        return f"{k}_done"

    @staticmethod
    def _failed_key(kind: str) -> str:
        k = str(kind).strip() or "daily"
        return f"{k}_failed"

    def _done_set_unlocked(self, kind: str = "daily") -> Set[str]:
        key = self._done_key(kind)
        items = self.state.get(key, [])
        if not isinstance(items, list):
            return set()
        return {str(x) for x in items if str(x).strip()}

    def done_set(self, kind: str = "daily") -> Set[str]:
        with self._lock:
            return self._done_set_unlocked(kind)

    def mark_done(self, kind: str, key: str) -> None:
        if not self.enabled:
            return
        with self._lock:
            done_key = self._done_key(kind)
            failed_key = self._failed_key(kind)
            done_items = self._done_set_unlocked(kind)
            k = str(key).strip()
            if k and k not in done_items:
                done_items.add(k)
                self.state[done_key] = sorted(done_items)
            failed_map = self.state.get(failed_key, {})
            if isinstance(failed_map, dict) and k in failed_map:
                failed_map.pop(k, None)
                self.state[failed_key] = failed_map
            self._touch()

    def mark_failed(self, kind: str, key: str, error: str) -> None:
        if not self.enabled:
            return
        with self._lock:
            failed_key = self._failed_key(kind)
            failed_map = self.state.get(failed_key, {})
            if not isinstance(failed_map, dict):
                failed_map = {}
            failed_map[str(key).strip()] = str(error)[:300]
            self.state[failed_key] = failed_map
            self._touch()

    def _touch(self) -> None:
        self.state["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        self._dirty += 1
        if self._dirty >= self.flush_every:
            self.flush(force=True)

    def flush(self, force: bool = False) -> None:
        if not self.enabled:
            return
        with self._lock:
            if not force and self._dirty <= 0:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_name(f"{self.path.name}.{os.getpid()}.{time.time_ns()}.tmp")
            tmp_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp_path), str(self.path))
            self._dirty = 0
