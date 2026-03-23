from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

INDEX_SCHEMA_NAME = "qfrf.factor_result_index"
INDEX_SCHEMA_VERSION = 1
PREPROCESSING_KEYS = [
    "factor_nan_policy",
    "label_nan_policy",
    "winsorize_method",
    "standardize",
    "min_samples_per_day",
]


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_iso_utc_from_timestamp(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _safe_walk(root: Path):
    def _on_error(_err: OSError) -> None:
        return None

    return os.walk(root, topdown=True, onerror=_on_error)


def _default_stats() -> dict[str, int]:
    return {
        "factor_result_count": 0,
        "batch_summary_count": 0,
        "coverage_report_count": 0,
        "backtest_count": 0,
    }


def _discover_batch_summaries(artifacts_root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for dirpath, _, filenames in _safe_walk(artifacts_root):
        if "factor_summary.csv" not in filenames:
            continue
        p = Path(dirpath) / "factor_summary.csv"
        out.append(
            {
                "path": str(p.resolve()),
                "generated_at": _to_iso_utc_from_timestamp(p.stat().st_mtime),
            }
        )
    return sorted(out, key=lambda x: str(x["path"]))


def _discover_coverage_reports(artifacts_root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for dirpath, _, filenames in _safe_walk(artifacts_root):
        if "factor_nan_coverage_report.json" not in filenames:
            continue
        json_path = Path(dirpath) / "factor_nan_coverage_report.json"
        csv_path = Path(dirpath) / "factor_nan_coverage_report.csv"
        out.append(
            {
                "json_path": str(json_path.resolve()),
                "csv_path": str(csv_path.resolve()) if csv_path.exists() else "",
                "generated_at": _to_iso_utc_from_timestamp(json_path.stat().st_mtime),
            }
        )
    return sorted(out, key=lambda x: str(x["json_path"]))


def _discover_backtests(artifacts_root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    required_files = ("done.marker", "summary.json", "equity_curve.parquet", "trades.parquet", "positions.parquet")
    for dirpath, _, filenames in _safe_walk(artifacts_root):
        if "summary.json" not in filenames:
            continue
        base = Path(dirpath)
        if any(not (base / name).exists() for name in required_files):
            continue
        summary_path = base / "summary.json"
        payload = _safe_read_json(summary_path)
        if not isinstance(payload, dict):
            continue
        if "total_return" not in payload and "trade_count" not in payload:
            continue
        out.append(
            {
                "factor_name": str(payload.get("factor_name", "")),
                "label_name": str(payload.get("label_name", "")),
                "start": str(payload.get("start", "")),
                "end": str(payload.get("end", "")),
                "n_quantiles": int(payload.get("n_quantiles", 0) or 0),
                "preprocessing_hash": str(payload.get("preprocessing_hash", "")),
                "k": payload.get("k"),
                "rebalance_freq": payload.get("rebalance_freq"),
                "summary_path": str(summary_path.resolve()),
                "equity_curve_path": str((base / "equity_curve.parquet").resolve()),
                "trades_path": str((base / "trades.parquet").resolve()),
                "positions_path": str((base / "positions.parquet").resolve()),
                "done_marker_path": str((base / "done.marker").resolve()) if (base / "done.marker").exists() else "",
                "generated_at": _to_iso_utc_from_timestamp(summary_path.stat().st_mtime),
            }
        )
    return sorted(out, key=lambda x: str(x["summary_path"]))


def _preprocessing_snapshot(summary: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    snapshot = {k: summary.get(k) for k in PREPROCESSING_KEYS}
    has_complete_keys = all(k in summary for k in PREPROCESSING_KEYS)
    return snapshot, has_complete_keys


def _preprocessing_hash(snapshot: dict[str, Any]) -> str:
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _discover_factor_results(artifacts_root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    required_files = {
        "done_marker": "done.marker",
        "daily_ic_parquet": "daily_ic.parquet",
        "rolling_ic_parquet": "rolling_ic.parquet",
        "daily_quantile_returns_parquet": "daily_quantile_returns.parquet",
        "daily_spread_parquet": "daily_spread.parquet",
        "factor_distribution_parquet": "factor_distribution.parquet",
    }
    for dirpath, _, filenames in _safe_walk(artifacts_root):
        if "summary.json" not in filenames:
            continue
        base = Path(dirpath)
        summary_path = base / "summary.json"
        summary = _safe_read_json(summary_path)
        if not isinstance(summary, dict):
            continue
        if "factor_name" not in summary or "label_name" not in summary:
            continue
        if any(not (base / name).exists() for name in required_files.values()):
            continue
        if not (base / "report.md").exists():
            continue

        preprocessing_snapshot, has_complete_preprocessing = _preprocessing_snapshot(summary)
        preprocessing_hash = _preprocessing_hash(preprocessing_snapshot)
        generated_at = str(summary.get("generated_at") or summary.get("generated_at_utc") or "").strip()
        if not generated_at:
            generated_at = _to_iso_utc_from_timestamp(summary_path.stat().st_mtime)

        factor_name = str(summary.get("factor_name", ""))
        label_name = str(summary.get("label_name", ""))
        start = str(summary.get("start", ""))
        end = str(summary.get("end", ""))
        n_quantiles = int(summary.get("n_quantiles", 0) or 0)
        group_key = "|".join([factor_name, label_name, start, end, str(n_quantiles), preprocessing_hash])
        if not has_complete_preprocessing:
            group_key = "|".join([group_key, f"legacy_root={str(base.resolve())}"])
        result_id = hashlib.sha256(f"{str(base.resolve())}|{generated_at}".encode("utf-8")).hexdigest()[:16]

        record = {
            "result_id": result_id,
            "group_key": group_key,
            "factor_name": factor_name,
            "label_name": label_name,
            "start_date": start,
            "end_date": end,
            "n_quantiles": n_quantiles,
            "preprocessing_hash": preprocessing_hash,
            "preprocessing_snapshot": preprocessing_snapshot,
            "preprocessing_complete": has_complete_preprocessing,
            "generated_at": generated_at,
            "status": "success",
            "summary_metrics": {
                "mean_ic": summary.get("mean_ic"),
                "ic_ir": summary.get("ic_ir"),
                "spread_ir": summary.get("spread_ir"),
                "avg_daily_coverage": summary.get("avg_daily_coverage"),
                "coverage_days": summary.get("coverage_days"),
                "valid_days": summary.get("ic_valid_days", summary.get("valid_days")),
                "monotonicity_score": summary.get("monotonicity_score"),
            },
            "artifact_paths": {
                "summary_json": str(summary_path.resolve()),
                "report_md": str((base / "report.md").resolve()) if (base / "report.md").exists() else "",
                **{k: str((base / v).resolve()) for k, v in required_files.items()},
                "daily_load_stats_parquet": str((base / "daily_load_stats.parquet").resolve())
                if (base / "daily_load_stats.parquet").exists()
                else "",
            },
            "artifact_root": str(base.resolve()),
        }
        out.append(record)
    return out


def _mark_latest_versions(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_group: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        by_group.setdefault(str(r["group_key"]), []).append(r)
    for _, group_records in by_group.items():
        group_records.sort(key=lambda x: str(x["generated_at"]), reverse=True)
        for idx, row in enumerate(group_records):
            row["is_latest"] = idx == 0
            row["version_rank"] = idx + 1
    records.sort(
        key=lambda x: (
            str(x["factor_name"]),
            str(x["label_name"]),
            str(x["start_date"]),
            str(x["end_date"]),
            str(x["group_key"]),
            -int(x.get("version_rank", 0)),
        )
    )
    return records


def _attach_backtests(records: list[dict[str, Any]], backtests: list[dict[str, Any]]) -> None:
    by_context: dict[tuple[str, str, str, str, int, str], list[dict[str, Any]]] = {}
    for bt in backtests:
        factor_name = str(bt.get("factor_name", ""))
        label_name = str(bt.get("label_name", ""))
        start = str(bt.get("start", ""))
        end = str(bt.get("end", ""))
        n_quantiles = int(bt.get("n_quantiles", 0) or 0)
        pre_hash = str(bt.get("preprocessing_hash", ""))
        # Strict context matching only; legacy context-less backtests are not auto-linked.
        if not factor_name or not label_name or not start or not end or n_quantiles <= 0 or not pre_hash:
            continue
        key = (factor_name, label_name, start, end, n_quantiles, pre_hash)
        by_context.setdefault(key, []).append(bt)
    for bt_list in by_context.values():
        bt_list.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    for r in records:
        key = (
            str(r["factor_name"]),
            str(r.get("label_name", "")),
            str(r.get("start_date", "")),
            str(r.get("end_date", "")),
            int(r.get("n_quantiles", 0) or 0),
            str(r.get("preprocessing_hash", "")),
        )
        r["linked_backtests"] = by_context.get(key, [])


def _normalize_factor_result_record(row: dict[str, Any]) -> dict[str, Any]:
    factor_name = str(row.get("factor_name", ""))
    label_name = str(row.get("label_name", ""))
    start_date = str(row.get("start_date", row.get("start", "")))
    end_date = str(row.get("end_date", row.get("end", "")))
    n_quantiles = int(row.get("n_quantiles", 0) or 0)
    preprocessing_snapshot = row.get("preprocessing_snapshot")
    if not isinstance(preprocessing_snapshot, dict):
        preprocessing_snapshot = {}
    preprocessing_complete = bool(row.get("preprocessing_complete", False))
    if not preprocessing_complete and preprocessing_snapshot:
        preprocessing_complete = all(k in preprocessing_snapshot for k in PREPROCESSING_KEYS)
    preprocessing_hash = str(row.get("preprocessing_hash", "")).strip() or _preprocessing_hash(preprocessing_snapshot)
    artifact_root = str(row.get("artifact_root", "")).strip()
    group_key = str(row.get("group_key", "")).strip()
    if not group_key:
        group_key = "|".join([factor_name, label_name, start_date, end_date, str(n_quantiles), preprocessing_hash])
        if not preprocessing_complete and artifact_root:
            group_key = "|".join([group_key, f"legacy_root={artifact_root}"])

    generated_at = str(row.get("generated_at", "")).strip() or _utc_iso_now()
    result_id = str(row.get("result_id", "")).strip()
    if not result_id:
        seed = f"{artifact_root}|{generated_at}|{factor_name}|{label_name}|{group_key}"
        result_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]

    metrics = row.get("summary_metrics")
    if not isinstance(metrics, dict):
        metrics = {}
    summary_metrics = {
        "mean_ic": row.get("mean_ic", metrics.get("mean_ic")),
        "ic_ir": row.get("ic_ir", metrics.get("ic_ir")),
        "spread_ir": row.get("spread_ir", metrics.get("spread_ir")),
        "avg_daily_coverage": row.get("avg_daily_coverage", metrics.get("avg_daily_coverage")),
        "coverage_days": row.get("coverage_days", metrics.get("coverage_days")),
        "valid_days": row.get("valid_days", metrics.get("valid_days")),
        "monotonicity_score": row.get("monotonicity_score", metrics.get("monotonicity_score")),
    }

    paths = row.get("artifact_paths")
    if not isinstance(paths, dict):
        paths = {}
    artifact_paths = {
        "summary_json": str(paths.get("summary_json", row.get("summary_json", ""))),
        "report_md": str(paths.get("report_md", row.get("report_md", ""))),
        "done_marker": str(paths.get("done_marker", row.get("done_marker", ""))),
        "daily_ic_parquet": str(paths.get("daily_ic_parquet", row.get("daily_ic_parquet", ""))),
        "rolling_ic_parquet": str(paths.get("rolling_ic_parquet", row.get("rolling_ic_parquet", ""))),
        "daily_quantile_returns_parquet": str(
            paths.get("daily_quantile_returns_parquet", row.get("daily_quantile_returns_parquet", ""))
        ),
        "daily_spread_parquet": str(paths.get("daily_spread_parquet", row.get("daily_spread_parquet", ""))),
        "factor_distribution_parquet": str(
            paths.get("factor_distribution_parquet", row.get("factor_distribution_parquet", ""))
        ),
        "daily_load_stats_parquet": str(
            paths.get("daily_load_stats_parquet", row.get("daily_load_stats_parquet", ""))
        ),
    }

    linked_backtests = row.get("linked_backtests")
    if not isinstance(linked_backtests, list):
        linked_backtests = []

    return {
        "result_id": result_id,
        "group_key": group_key,
        "factor_name": factor_name,
        "label_name": label_name,
        "start_date": start_date,
        "end_date": end_date,
        "n_quantiles": n_quantiles,
        "preprocessing_hash": preprocessing_hash,
        "preprocessing_snapshot": preprocessing_snapshot,
        "preprocessing_complete": preprocessing_complete,
        "generated_at": generated_at,
        "status": str(row.get("status", "success")),
        "summary_metrics": summary_metrics,
        "artifact_paths": artifact_paths,
        "artifact_root": artifact_root,
        "linked_backtests": linked_backtests,
        "is_latest": bool(row.get("is_latest", False)),
        "version_rank": int(row.get("version_rank", 0) or 0),
    }


def normalize_factor_result_index(payload: dict[str, Any]) -> dict[str, Any]:
    rows_raw = payload.get("factor_results", [])
    rows: list[dict[str, Any]] = []
    if isinstance(rows_raw, list):
        for row in rows_raw:
            if isinstance(row, dict):
                rows.append(_normalize_factor_result_record(row))
    rows = _mark_latest_versions(rows)

    batch_summaries = payload.get("batch_summaries", [])
    if not isinstance(batch_summaries, list):
        batch_summaries = []
    coverage_reports = payload.get("coverage_reports", [])
    if not isinstance(coverage_reports, list):
        coverage_reports = []
    backtests = payload.get("backtests", [])
    if not isinstance(backtests, list):
        backtests = []
    _attach_backtests(rows, [bt for bt in backtests if isinstance(bt, dict)])

    stats = payload.get("stats")
    if not isinstance(stats, dict):
        stats = _default_stats()
    merged_stats = _default_stats()
    for k in merged_stats:
        merged_stats[k] = int(stats.get(k, merged_stats[k]) or 0)
    merged_stats["factor_result_count"] = len(rows)
    merged_stats["batch_summary_count"] = len(batch_summaries)
    merged_stats["coverage_report_count"] = len(coverage_reports)
    merged_stats["backtest_count"] = len(backtests)

    return {
        "schema_name": INDEX_SCHEMA_NAME,
        "schema_version": INDEX_SCHEMA_VERSION,
        "generated_at_utc": str(payload.get("generated_at_utc", "")).strip() or _utc_iso_now(),
        "artifacts_root": str(payload.get("artifacts_root", "")),
        "stats": merged_stats,
        "factor_results": rows,
        "batch_summaries": batch_summaries,
        "coverage_reports": coverage_reports,
        "backtests": backtests,
    }


def _resolve_index_path(artifacts_root: str | Path, index_path: str | Path | None) -> Path:
    if index_path is not None:
        return Path(index_path)
    return Path(artifacts_root) / "panel" / "factor_result_index.json"


def build_factor_result_index(
    *,
    artifacts_root: str | Path = "artifacts",
    index_path: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(artifacts_root)
    factor_results = _discover_factor_results(root)
    factor_results = _mark_latest_versions(factor_results)
    backtests = _discover_backtests(root)
    _attach_backtests(factor_results, backtests)
    payload = {
        "schema_name": INDEX_SCHEMA_NAME,
        "schema_version": INDEX_SCHEMA_VERSION,
        "generated_at_utc": _utc_iso_now(),
        "artifacts_root": str(root.resolve()),
        "stats": _default_stats(),
        "factor_results": factor_results,
        "batch_summaries": _discover_batch_summaries(root),
        "coverage_reports": _discover_coverage_reports(root),
        "backtests": backtests,
    }
    payload = normalize_factor_result_index(payload)

    p = _resolve_index_path(root, index_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def load_factor_result_index(
    *,
    artifacts_root: str | Path = "artifacts",
    index_path: str | Path | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    root = Path(artifacts_root)
    p = _resolve_index_path(root, index_path)
    if refresh or (not p.exists()):
        return build_factor_result_index(artifacts_root=artifacts_root, index_path=index_path)
    payload = _safe_read_json(p)
    if not isinstance(payload, dict):
        return build_factor_result_index(artifacts_root=artifacts_root, index_path=index_path)
    normalized = normalize_factor_result_index(payload)
    expected_root = str(root.resolve())
    loaded_root = str(Path(normalized.get("artifacts_root", "") or root).resolve())
    root_changed = loaded_root != expected_root
    normalized["artifacts_root"] = expected_root
    if root_changed:
        return build_factor_result_index(artifacts_root=artifacts_root, index_path=index_path)
    if normalized != payload:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def latest_factor_results(index_payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = index_payload.get("factor_results", [])
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict) and bool(r.get("is_latest"))]


def versions_for_group(index_payload: dict[str, Any], group_key: str) -> list[dict[str, Any]]:
    rows = index_payload.get("factor_results", [])
    if not isinstance(rows, list):
        return []
    out = [r for r in rows if isinstance(r, dict) and str(r.get("group_key", "")) == str(group_key)]
    out.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    return out
