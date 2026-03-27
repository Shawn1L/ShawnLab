from __future__ import annotations

from typing import Any


def normalize_compare_queue(
    *,
    compare_queue_ids: list[str],
    available_result_ids: list[str],
    max_size: int = 6,
) -> tuple[list[str], bool]:
    available = {str(x) for x in available_result_ids if str(x)}
    seen: set[str] = set()
    out: list[str] = []
    for rid in compare_queue_ids:
        key = str(rid or "").strip()
        if not key or key in seen or key not in available:
            continue
        seen.add(key)
        out.append(key)
    truncated = len(out) > int(max_size)
    if truncated:
        out = out[: int(max_size)]
    return out, truncated


def build_result_stream_view(
    *,
    table_df: Any,
    selected_result_id: str | None,
    compare_queue_ids: list[str],
) -> Any:
    out = table_df.copy()
    selected = str(selected_result_id or "").strip()
    queue = {str(x) for x in compare_queue_ids if str(x)}
    states: list[str] = []
    for rid in out.get("result_id", []):
        key = str(rid or "").strip()
        if key and key == selected:
            states.append("selected")
        elif key in queue:
            states.append("compare-queued")
        else:
            states.append("default")
    out["row_state"] = states
    return out
