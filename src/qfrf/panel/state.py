from __future__ import annotations

from typing import Any, Mapping

OVERVIEW_QUERY_KEYS = [
    "sort_by",
    "low_coverage_mode",
    "min_coverage",
    "min_valid_days",
    "factors",
    "labels",
    "quantiles",
    "date_start",
    "date_end",
]


def _to_scalar(v: Any) -> str:
    if isinstance(v, list):
        return str(v[0]) if v else ""
    return str(v) if v is not None else ""


def parse_csv_param(v: Any) -> list[str]:
    raw = _to_scalar(v).strip()
    if not raw:
        return []
    return [x for x in [s.strip() for s in raw.split(",")] if x]


def parse_int_csv_param(v: Any) -> list[int]:
    out: list[int] = []
    for s in parse_csv_param(v):
        try:
            out.append(int(s))
        except Exception:
            continue
    return out


def parse_float_param(v: Any, default: float) -> float:
    raw = _to_scalar(v).strip()
    try:
        return float(raw)
    except Exception:
        return float(default)


def parse_int_param(v: Any, default: int) -> int:
    raw = _to_scalar(v).strip()
    try:
        return int(raw)
    except Exception:
        return int(default)


def read_overview_state_from_query(query_params: Mapping[str, Any]) -> dict[str, Any]:
    sort_by = _to_scalar(query_params.get("sort_by", "ic_ir")).strip() or "ic_ir"
    low_coverage_mode = _to_scalar(query_params.get("low_coverage_mode", "gray")).strip() or "gray"
    return {
        "sort_by": sort_by,
        "low_coverage_mode": low_coverage_mode,
        "min_coverage": parse_float_param(query_params.get("min_coverage"), 0.8),
        "min_valid_days": parse_int_param(query_params.get("min_valid_days"), 0),
        "factors": parse_csv_param(query_params.get("factors")),
        "labels": parse_csv_param(query_params.get("labels")),
        "quantiles": parse_int_csv_param(query_params.get("quantiles")),
        "date_start": _to_scalar(query_params.get("date_start")).strip() or None,
        "date_end": _to_scalar(query_params.get("date_end")).strip() or None,
    }


def build_overview_query_params(state: Mapping[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    out["sort_by"] = str(state.get("sort_by", "ic_ir"))
    out["low_coverage_mode"] = str(state.get("low_coverage_mode", "gray"))
    out["min_coverage"] = str(float(state.get("min_coverage", 0.8)))
    out["min_valid_days"] = str(int(state.get("min_valid_days", 0)))
    factors = [str(x) for x in state.get("factors", []) if str(x)]
    labels = [str(x) for x in state.get("labels", []) if str(x)]
    quantiles = [str(int(x)) for x in state.get("quantiles", [])]
    if factors:
        out["factors"] = ",".join(factors)
    if labels:
        out["labels"] = ",".join(labels)
    if quantiles:
        out["quantiles"] = ",".join(quantiles)
    date_start = state.get("date_start")
    date_end = state.get("date_end")
    if date_start:
        out["date_start"] = str(date_start)
    if date_end:
        out["date_end"] = str(date_end)
    return out

