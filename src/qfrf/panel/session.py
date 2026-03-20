from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _normalize_tags_map(raw: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not isinstance(raw, dict):
        return out
    for factor, tags in raw.items():
        key = str(factor).strip()
        if not key:
            continue
        if not isinstance(tags, list):
            continue
        clean = sorted({str(t).strip() for t in tags if str(t).strip()})
        out[key] = clean
    return out


def load_factor_tags(*, store_dir: str | Path) -> dict[str, list[str]]:
    p = Path(store_dir) / "factor_tags.json"
    return _normalize_tags_map(_safe_read_json(p, {}))


def save_factor_tags(*, store_dir: str | Path, tags_map: dict[str, list[str]]) -> Path:
    p = Path(store_dir) / "factor_tags.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = _normalize_tags_map(tags_map)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def upsert_factor_tags(
    *,
    store_dir: str | Path,
    factor_name: str,
    tags: list[str],
) -> dict[str, list[str]]:
    data = load_factor_tags(store_dir=store_dir)
    key = str(factor_name).strip()
    if key:
        data[key] = sorted({str(t).strip() for t in tags if str(t).strip()})
    save_factor_tags(store_dir=store_dir, tags_map=data)
    return data


def filter_rows_by_tags(
    rows: list[dict[str, Any]],
    *,
    required_tags: list[str],
    tags_map: dict[str, list[str]],
) -> list[dict[str, Any]]:
    wanted = {str(t).strip() for t in required_tags if str(t).strip()}
    if not wanted:
        return [r for r in rows if isinstance(r, dict)]
    out: list[dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        factor = str(r.get("factor_name", "")).strip()
        row_tags = set(tags_map.get(factor, []))
        if wanted.issubset(row_tags):
            out.append(r)
    return out


def _normalize_sessions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        item = {
            "session_id": str(s.get("session_id", "")),
            "name": str(s.get("name", "")),
            "description": str(s.get("description", "")),
            "created_at_utc": str(s.get("created_at_utc", "")),
            "updated_at_utc": str(s.get("updated_at_utc", "")),
            "result_ids": [str(x) for x in s.get("result_ids", []) if str(x)],
            "results": [
                {
                    **x,
                    "result_id": str(x.get("result_id", "")),
                    "factor_name": str(x.get("factor_name", "")),
                    "label_name": str(x.get("label_name", "")),
                    "start_date": str(x.get("start_date", "")),
                    "end_date": str(x.get("end_date", "")),
                    "n_quantiles": int(x.get("n_quantiles", 0) or 0),
                    "generated_at": str(x.get("generated_at", "")),
                    "preprocessing_hash": str(x.get("preprocessing_hash", "")),
                }
                for x in s.get("results", [])
                if isinstance(x, dict)
            ],
            "task_ids": [str(x) for x in s.get("task_ids", []) if str(x)],
            "tasks": [x for x in s.get("tasks", []) if isinstance(x, dict)],
            "params_snapshots": [x for x in s.get("params_snapshots", []) if isinstance(x, dict)],
            "tags": sorted({str(x) for x in s.get("tags", []) if str(x)}),
        }
        if not item["session_id"]:
            continue
        out.append(item)
    return out


def load_research_sessions(*, store_dir: str | Path) -> list[dict[str, Any]]:
    p = Path(store_dir) / "research_sessions.json"
    return _normalize_sessions(_safe_read_json(p, []))


def save_research_sessions(*, store_dir: str | Path, sessions: list[dict[str, Any]]) -> Path:
    p = Path(store_dir) / "research_sessions.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = _normalize_sessions(sessions)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def create_research_session(
    *,
    store_dir: str | Path,
    name: str,
    description: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    sessions = load_research_sessions(store_dir=store_dir)
    now = _utc_now()
    session = {
        "session_id": uuid.uuid4().hex[:12],
        "name": str(name).strip() or f"session_{now.replace(':', '').replace('-', '')}",
        "description": str(description).strip(),
        "created_at_utc": now,
        "updated_at_utc": now,
        "result_ids": [],
        "results": [],
        "task_ids": [],
        "tasks": [],
        "params_snapshots": [],
        "tags": sorted({str(x).strip() for x in (tags or []) if str(x).strip()}),
    }
    sessions.append(session)
    save_research_sessions(store_dir=store_dir, sessions=sessions)
    return session


def attach_result_to_session(
    *,
    store_dir: str | Path,
    session_id: str,
    result: dict[str, Any],
) -> list[dict[str, Any]]:
    sessions = load_research_sessions(store_dir=store_dir)
    now = _utc_now()
    rid = str(result.get("result_id", ""))
    context = {
        "result_id": rid,
        "factor_name": str(result.get("factor_name", "")),
        "label_name": str(result.get("label_name", "")),
        "start_date": str(result.get("start_date", "")),
        "end_date": str(result.get("end_date", "")),
        "n_quantiles": int(result.get("n_quantiles", 0) or 0),
        "generated_at": str(result.get("generated_at", "")),
        "preprocessing_hash": str(result.get("preprocessing_hash", "")),
    }
    for s in sessions:
        if str(s.get("session_id", "")) != str(session_id):
            continue
        if rid and rid not in s["result_ids"]:
            s["result_ids"].append(rid)
        existing_idx = next(
            (
                idx
                for idx, x in enumerate(s["results"])
                if isinstance(x, dict) and str(x.get("result_id", "")) == rid
            ),
            -1,
        )
        if rid and existing_idx >= 0:
            s["results"][existing_idx] = context
        elif rid:
            s["results"].append(context)
        s["updated_at_utc"] = now
        break
    save_research_sessions(store_dir=store_dir, sessions=sessions)
    return sessions


def attach_task_to_session(
    *,
    store_dir: str | Path,
    session_id: str,
    task: dict[str, Any],
) -> list[dict[str, Any]]:
    sessions = load_research_sessions(store_dir=store_dir)
    now = _utc_now()
    tid = str(task.get("task_id", ""))
    snapshot = {
        "task_id": tid,
        "task_type": str(task.get("task_type", "")),
        "status": str(task.get("status", "")),
        "created_at": str(task.get("created_at", "")),
        "started_at": str(task.get("started_at", "")),
        "ended_at": str(task.get("ended_at", "")),
        "params": task.get("params", {}) if isinstance(task.get("params"), dict) else {},
        "artifact_path": str(task.get("artifact_path", "")),
        "retry_of": str(task.get("retry_of", "")),
    }
    for s in sessions:
        if str(s.get("session_id", "")) != str(session_id):
            continue
        if tid and tid not in s["task_ids"]:
            s["task_ids"].append(tid)
        existing_idx = next(
            (
                idx
                for idx, x in enumerate(s["tasks"])
                if isinstance(x, dict) and str(x.get("task_id", "")) == tid
            ),
            -1,
        )
        if tid and existing_idx >= 0:
            s["tasks"][existing_idx] = snapshot
        elif tid:
            s["tasks"].append(snapshot)
        s["updated_at_utc"] = now
        break
    save_research_sessions(store_dir=store_dir, sessions=sessions)
    return sessions


def attach_params_snapshot_to_session(
    *,
    store_dir: str | Path,
    session_id: str,
    params: dict[str, Any],
    source: str,
    linked_result_id: str = "",
    linked_task_id: str = "",
) -> list[dict[str, Any]]:
    sessions = load_research_sessions(store_dir=store_dir)
    now = _utc_now()
    snapshot = {
        "captured_at_utc": now,
        "source": str(source),
        "linked_result_id": str(linked_result_id),
        "linked_task_id": str(linked_task_id),
        "params": dict(params) if isinstance(params, dict) else {},
    }
    for s in sessions:
        if str(s.get("session_id", "")) != str(session_id):
            continue
        s["params_snapshots"].append(snapshot)
        s["updated_at_utc"] = now
        break
    save_research_sessions(store_dir=store_dir, sessions=sessions)
    return sessions
