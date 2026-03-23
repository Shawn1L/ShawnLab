from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from qfrf.panel.artifact_index import (
    INDEX_SCHEMA_NAME,
    INDEX_SCHEMA_VERSION,
    build_factor_result_index,
    latest_factor_results,
    load_factor_result_index,
    versions_for_group,
)


def _touch(path: Path, content: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_research_result(
    root: Path,
    *,
    factor_name: str,
    label_name: str,
    start: str,
    end: str,
    n_quantiles: int,
    generated_at: str,
    mean_ic: float,
) -> Path:
    base = root / "artifacts" / "research" / factor_name / label_name / generated_at.replace(":", "").replace("-", "")
    base.mkdir(parents=True, exist_ok=True)
    summary = {
        "factor_name": factor_name,
        "label_name": label_name,
        "start": start,
        "end": end,
        "n_quantiles": n_quantiles,
        "factor_nan_policy": "cross_section_median",
        "label_nan_policy": "drop",
        "winsorize_method": "mad",
        "standardize": True,
        "generated_at": generated_at,
        "mean_ic": mean_ic,
        "ic_ir": mean_ic * 10,
        "spread_ir": mean_ic * 5,
        "avg_daily_coverage": 0.9,
        "coverage_days": 10,
        "valid_days": 10,
        "min_samples_per_day": 30,
    }
    _touch(base / "summary.json", json.dumps(summary, ensure_ascii=False))
    _touch(base / "daily_ic.parquet", "x")
    _touch(base / "rolling_ic.parquet", "x")
    _touch(base / "daily_quantile_returns.parquet", "x")
    _touch(base / "daily_spread.parquet", "x")
    _touch(base / "factor_distribution.parquet", "x")
    _touch(base / "report.md", "# report")
    _touch(base / "done.marker", json.dumps({"status": "done"}, ensure_ascii=False))
    return base


def test_build_index_discovers_artifacts_and_marks_latest():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        _write_research_result(
            root,
        factor_name="ret_20",
        label_name="label_fwd_5",
        start="2025-01-01",
        end="2025-01-10",
        n_quantiles=10,
        generated_at="2026-03-19T10:00:00Z",
        mean_ic=0.01,
        )
        _write_research_result(
            root,
        factor_name="ret_20",
        label_name="label_fwd_5",
        start="2025-01-01",
        end="2025-01-10",
        n_quantiles=10,
        generated_at="2026-03-19T11:00:00Z",
        mean_ic=0.02,
        )

        _touch(root / "artifacts" / "research_batch" / "factor_summary.csv", "factor_name,ic_ir\nret_20,0.1\n")
        _touch(root / "artifacts" / "reports" / "factor_nan_coverage_report.json", json.dumps({"summary": {}}))
        _touch(
            root / "artifacts" / "reports" / "factor_nan_coverage_report.csv",
            "factor_name,first_non_nan_date\nret_20,2025-01-01\n",
        )

        backtest_dir = root / "artifacts" / "backtest_ret20_top50"
        backtest_summary = {
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "start": "2025-01-01",
            "end": "2025-01-10",
            "n_quantiles": 10,
            "preprocessing_hash": "1f93daeb3d39",
            "k": 50,
            "rebalance_freq": "daily",
            "total_return": 0.1,
            "trade_count": 100,
        }
        _touch(backtest_dir / "summary.json", json.dumps(backtest_summary, ensure_ascii=False))
        _touch(backtest_dir / "equity_curve.parquet", "x")
        _touch(backtest_dir / "trades.parquet", "x")
        _touch(backtest_dir / "positions.parquet", "x")
        _touch(backtest_dir / "done.marker", json.dumps({"status": "done"}, ensure_ascii=False))
        mismatched_backtest_dir = root / "artifacts" / "backtest_ret20_mismatch"
        mismatched_summary = dict(backtest_summary)
        mismatched_summary["label_name"] = "label_fwd_10"
        _touch(mismatched_backtest_dir / "summary.json", json.dumps(mismatched_summary, ensure_ascii=False))
        _touch(mismatched_backtest_dir / "equity_curve.parquet", "x")
        _touch(mismatched_backtest_dir / "trades.parquet", "x")
        _touch(mismatched_backtest_dir / "positions.parquet", "x")
        _touch(mismatched_backtest_dir / "done.marker", json.dumps({"status": "done"}, ensure_ascii=False))

        index_path = root / "artifacts" / "panel" / "factor_result_index.json"
        payload = build_factor_result_index(artifacts_root=root / "artifacts", index_path=index_path)
        assert index_path.exists()
        assert payload["schema_name"] == INDEX_SCHEMA_NAME
        assert payload["schema_version"] == INDEX_SCHEMA_VERSION
        assert payload["stats"]["factor_result_count"] == 2
        assert payload["stats"]["batch_summary_count"] == 1
        assert payload["stats"]["coverage_report_count"] == 1
        assert payload["stats"]["backtest_count"] == 2

        latest = latest_factor_results(payload)
        assert len(latest) == 1
        latest_one = latest[0]
        assert latest_one["factor_name"] == "ret_20"
        assert latest_one["is_latest"] is True
        assert latest_one["generated_at"] == "2026-03-19T11:00:00Z"
        assert latest_one["artifact_paths"]["summary_json"].endswith("summary.json")
        assert len(latest_one["linked_backtests"]) == 1
        assert latest_one["linked_backtests"][0]["end"] == "2025-01-10"

        versions = versions_for_group(payload, str(latest_one["group_key"]))
        assert len(versions) == 2
        assert versions[0]["generated_at"] == "2026-03-19T11:00:00Z"
        assert versions[1]["generated_at"] == "2026-03-19T10:00:00Z"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_load_index_reads_existing_file():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        artifacts = root / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        p = artifacts / "panel" / "factor_result_index.json"
        payload = {"generated_at_utc": "2026-03-19T00:00:00Z", "factor_results": [], "stats": {}}
        _touch(p, json.dumps(payload, ensure_ascii=False))

        loaded = load_factor_result_index(artifacts_root=artifacts, index_path=p, refresh=False)
        assert loaded["generated_at_utc"] == "2026-03-19T00:00:00Z"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_load_index_migrates_legacy_schema():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        artifacts = root / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        p = artifacts / "panel" / "factor_result_index.json"
        legacy = {
            "generated_at_utc": "2026-03-19T00:00:00Z",
            "factor_results": [
                {
                    "factor_name": "ret_20",
                    "label_name": "label_fwd_5",
                    "start": "2025-01-01",
                    "end": "2025-01-10",
                    "n_quantiles": 10,
                    "generated_at": "2026-03-19T01:00:00Z",
                    "mean_ic": 0.02,
                    "ic_ir": 0.2,
                    "summary_json": "/tmp/summary.json",
                }
            ],
        }
        _touch(p, json.dumps(legacy, ensure_ascii=False))

        loaded = load_factor_result_index(artifacts_root=artifacts, index_path=p, refresh=False)
        assert loaded["schema_name"] == INDEX_SCHEMA_NAME
        assert loaded["schema_version"] == INDEX_SCHEMA_VERSION
        assert loaded["stats"]["factor_result_count"] == 1
        row = loaded["factor_results"][0]
        assert row["result_id"]
        assert row["group_key"]
        assert row["summary_metrics"]["mean_ic"] == 0.02
        assert row["artifact_paths"]["summary_json"] == "/tmp/summary.json"
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_load_index_default_path_follows_artifacts_root():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        _write_research_result(
            root / "a",
            factor_name="ret_a",
            label_name="label_fwd_5",
            start="2025-01-01",
            end="2025-01-10",
            n_quantiles=10,
            generated_at="2026-03-19T10:00:00Z",
            mean_ic=0.01,
        )
        _write_research_result(
            root / "b",
            factor_name="ret_b",
            label_name="label_fwd_5",
            start="2025-01-01",
            end="2025-01-10",
            n_quantiles=10,
            generated_at="2026-03-19T10:00:00Z",
            mean_ic=0.02,
        )
        a_payload = load_factor_result_index(artifacts_root=(root / "a" / "artifacts"), refresh=False)
        b_payload = load_factor_result_index(artifacts_root=(root / "b" / "artifacts"), refresh=False)
        assert a_payload["factor_results"][0]["factor_name"] == "ret_a"
        assert b_payload["factor_results"][0]["factor_name"] == "ret_b"
        assert Path(a_payload["artifacts_root"]).resolve() == (root / "a" / "artifacts").resolve()
        assert Path(b_payload["artifacts_root"]).resolve() == (root / "b" / "artifacts").resolve()
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_legacy_without_preprocessing_keeps_distinct_groups():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        artifacts = root / "artifacts"
        artifacts.mkdir(parents=True, exist_ok=True)
        p = artifacts / "panel" / "factor_result_index.json"
        legacy = {
            "generated_at_utc": "2026-03-19T00:00:00Z",
            "factor_results": [
                {
                    "factor_name": "ret_20",
                    "label_name": "label_fwd_5",
                    "start": "2025-01-01",
                    "end": "2025-01-10",
                    "n_quantiles": 10,
                    "generated_at": "2026-03-19T01:00:00Z",
                    "artifact_root": "/tmp/a",
                },
                {
                    "factor_name": "ret_20",
                    "label_name": "label_fwd_5",
                    "start": "2025-01-01",
                    "end": "2025-01-10",
                    "n_quantiles": 10,
                    "generated_at": "2026-03-19T02:00:00Z",
                    "artifact_root": "/tmp/b",
                },
            ],
        }
        _touch(p, json.dumps(legacy, ensure_ascii=False))
        loaded = load_factor_result_index(artifacts_root=artifacts, index_path=p, refresh=False)
        assert len(loaded["factor_results"]) == 2
        assert loaded["factor_results"][0]["group_key"] != loaded["factor_results"][1]["group_key"]
        assert loaded["stats"]["factor_result_count"] == 2
        assert len(latest_factor_results(loaded)) == 2
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_build_index_ignores_incomplete_results_without_done_marker():
    root = Path("artifacts") / f"test_panel_index_{uuid.uuid4().hex}"
    try:
        _write_research_result(
            root,
            factor_name="ret_20",
            label_name="label_fwd_5",
            start="2025-01-01",
            end="2025-01-10",
            n_quantiles=10,
            generated_at="2026-03-19T10:00:00Z",
            mean_ic=0.01,
        )
        # Simulate crash after summary/parquet/report produced but before done.marker.
        incomplete_dir = _write_research_result(
            root,
            factor_name="ret_30",
            label_name="label_fwd_5",
            start="2025-01-01",
            end="2025-01-10",
            n_quantiles=10,
            generated_at="2026-03-19T11:00:00Z",
            mean_ic=0.02,
        )
        (incomplete_dir / "done.marker").unlink()

        backtest_ok = root / "artifacts" / "backtest_ok"
        _touch(
            backtest_ok / "summary.json",
            json.dumps(
                {
                    "factor_name": "ret_20",
                    "label_name": "label_fwd_5",
                    "start": "2025-01-01",
                    "end": "2025-01-10",
                    "n_quantiles": 10,
                    "preprocessing_hash": "h1",
                    "k": 20,
                    "rebalance_freq": "weekly",
                    "total_return": 0.1,
                    "trade_count": 10,
                },
                ensure_ascii=False,
            ),
        )
        _touch(backtest_ok / "equity_curve.parquet", "x")
        _touch(backtest_ok / "trades.parquet", "x")
        _touch(backtest_ok / "positions.parquet", "x")
        _touch(backtest_ok / "done.marker", json.dumps({"status": "done"}, ensure_ascii=False))

        backtest_incomplete = root / "artifacts" / "backtest_incomplete"
        _touch(
            backtest_incomplete / "summary.json",
            json.dumps(
                {
                    "factor_name": "ret_20",
                    "label_name": "label_fwd_5",
                    "start": "2025-01-01",
                    "end": "2025-01-10",
                    "n_quantiles": 10,
                    "preprocessing_hash": "h1",
                    "k": 50,
                    "rebalance_freq": "daily",
                    "total_return": 0.2,
                    "trade_count": 20,
                },
                ensure_ascii=False,
            ),
        )
        _touch(backtest_incomplete / "equity_curve.parquet", "x")
        _touch(backtest_incomplete / "trades.parquet", "x")
        _touch(backtest_incomplete / "positions.parquet", "x")
        # intentionally no done.marker

        payload = build_factor_result_index(artifacts_root=root / "artifacts", index_path=root / "artifacts/panel/factor_result_index.json")
        factors = payload.get("factor_results", [])
        backtests = payload.get("backtests", [])
        assert len(factors) == 1
        assert str(factors[0].get("factor_name", "")) == "ret_20"
        assert len(backtests) == 1
        assert str(backtests[0].get("k", "")) == "20"
    finally:
        shutil.rmtree(root, ignore_errors=True)
