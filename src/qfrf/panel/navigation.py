from __future__ import annotations

from typing import Any


def resolve_selected_result_id(
    *,
    query_result_id: str | None,
    latest_rows: list[dict[str, Any]],
    all_rows: list[dict[str, Any]],
) -> tuple[str | None, list[str]]:
    latest_ids = [str(r.get("result_id", "")) for r in latest_rows if str(r.get("result_id", ""))]
    all_ids = {str(r.get("result_id", "")) for r in all_rows if str(r.get("result_id", ""))}

    selected: str | None = None
    qid = str(query_result_id or "").strip()
    # Allow deep-link selection to historical versions only within caller-provided scope (`all_rows`).
    if qid and qid in all_ids:
        selected = qid
    elif latest_ids:
        selected = latest_ids[0]

    options = list(latest_ids)
    if selected and selected not in options:
        options.insert(0, selected)
    return selected, options
