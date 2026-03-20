from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pandas as pd

from qfrf.panel.advanced import build_factor_correlation_matrix, build_nan_coverage_dataframe
from qfrf.panel.exporting import build_single_factor_export_bundle, build_single_factor_markdown
from qfrf.panel.session import (
    attach_params_snapshot_to_session,
    attach_result_to_session,
    attach_task_to_session,
    create_research_session,
    filter_rows_by_tags,
    load_factor_tags,
    load_research_sessions,
    upsert_factor_tags,
)


def test_single_factor_exports_contains_markdown_png_pdf():
    record = {
        "result_id": "rid_1",
        "factor_name": "ret_20",
        "label_name": "label_fwd_5",
        "start_date": "2025-01-01",
        "end_date": "2025-01-31",
        "generated_at": "2026-03-20T00:00:00Z",
        "summary_metrics": {"ic_ir": 0.5, "mean_ic": 0.05, "spread_ir": 0.3, "avg_daily_coverage": 0.9},
    }
    md = build_single_factor_markdown(record)
    assert "Single Factor Research Report" in md
    bundle = build_single_factor_export_bundle(record)
    assert set(bundle.keys()) == {"markdown", "png", "pdf"}
    assert bundle["markdown"].startswith(b"# Single Factor Research Report")
    assert bundle["png"][:8] == b"\x89PNG\r\n\x1a\n"
    assert bundle["pdf"].startswith(b"%PDF")


def test_nan_coverage_dataframe_reads_csv():
    root = Path("artifacts") / f"test_panel_phase7_{uuid.uuid4().hex}"
    try:
        reports = root / "reports"
        reports.mkdir(parents=True, exist_ok=True)
        csv_path = reports / "factor_nan_coverage_report.csv"
        csv_path.write_text(
            "factor_name,nan_ratio,coverage_ratio,first_non_nan_date\nret_20,0.1,0.9,2025-01-01\n",
            encoding="utf-8",
        )
        json_path = reports / "factor_nan_coverage_report.json"
        json_path.write_text(json.dumps({"by_factor": {}}), encoding="utf-8")
        payload = {
            "coverage_reports": [
                {
                    "csv_path": str(csv_path.resolve()),
                    "json_path": str(json_path.resolve()),
                    "generated_at": "2026-03-20T10:00:00Z",
                }
            ]
        }
        df = build_nan_coverage_dataframe(payload)
        assert not df.empty
        assert df.loc[0, "factor_name"] == "ret_20"
        assert float(df.loc[0, "coverage_ratio"]) == 0.9
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_factor_correlation_matrix_from_daily_ic():
    records = [
        {"result_id": "a", "factor_name": "ret_10"},
        {"result_id": "b", "factor_name": "ret_20"},
    ]
    artifacts_by_id = {
        "a": {"daily_ic": pd.DataFrame({"trade_date": ["2025-01-01", "2025-01-02", "2025-01-03"], "ic": [1.0, 2.0, 3.0]})},
        "b": {"daily_ic": pd.DataFrame({"trade_date": ["2025-01-01", "2025-01-02", "2025-01-03"], "ic": [1.0, 2.0, 3.0]})},
    }
    corr = build_factor_correlation_matrix(records=records, artifacts_by_id=artifacts_by_id)
    assert "ret_10" in corr.columns
    assert "ret_20" in corr.columns
    assert float(corr.loc["ret_10", "ret_20"]) > 0.99


def test_factor_correlation_matrix_rejects_mixed_context_records():
    records = [
        {
            "result_id": "a",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "preprocessing_hash": "h1",
        },
        {
            "result_id": "b",
            "factor_name": "ret_20",
            "label_name": "label_fwd_10",
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "n_quantiles": 5,
            "preprocessing_hash": "h2",
        },
    ]
    artifacts_by_id = {
        "a": {"daily_ic": pd.DataFrame({"trade_date": ["2025-01-01", "2025-01-02"], "ic": [1.0, 2.0]})},
        "b": {"daily_ic": pd.DataFrame({"trade_date": ["2025-01-01", "2025-01-02"], "ic": [1.0, 2.0]})},
    }
    corr = build_factor_correlation_matrix(records=records, artifacts_by_id=artifacts_by_id)
    assert corr.empty


def test_session_and_tags_workflow():
    root = Path("artifacts") / f"test_panel_phase7_{uuid.uuid4().hex}" / "panel"
    try:
        tags = load_factor_tags(store_dir=root)
        assert tags == {}
        tags = upsert_factor_tags(store_dir=root, factor_name="ret_20", tags=["momentum", "quality"])
        assert set(tags["ret_20"]) == {"momentum", "quality"}
        rows = [{"factor_name": "ret_20", "result_id": "r1"}, {"factor_name": "ret_10", "result_id": "r2"}]
        filtered = filter_rows_by_tags(rows, required_tags=["momentum"], tags_map=tags)
        assert [r["result_id"] for r in filtered] == ["r1"]

        s = create_research_session(store_dir=root, name="session_a", description="d1")
        sessions = attach_result_to_session(
            store_dir=root,
            session_id=str(s["session_id"]),
            result={
                "result_id": "r1",
                "factor_name": "ret_20",
                "label_name": "label_fwd_5",
                "preprocessing_hash": "h123",
            },
        )
        sessions = attach_task_to_session(
            store_dir=root,
            session_id=str(s["session_id"]),
            task={
                "task_id": "t1",
                "task_type": "single_eval",
                "status": "success",
                "params": {"factor_name": "ret_20"},
                "artifact_path": "/tmp/summary.json",
            },
        )
        sessions = attach_params_snapshot_to_session(
            store_dir=root,
            session_id=str(s["session_id"]),
            params={"factor_name": "ret_20", "n_quantiles": 10},
            source="detail_page",
            linked_result_id="r1",
            linked_task_id="t1",
        )
        assert len(sessions) == 1
        loaded = load_research_sessions(store_dir=root)
        assert loaded[0]["result_ids"] == ["r1"]
        assert loaded[0]["results"][0]["preprocessing_hash"] == "h123"
        assert loaded[0]["task_ids"] == ["t1"]
        assert len(loaded[0]["tasks"]) == 1
        assert len(loaded[0]["params_snapshots"]) == 1
    finally:
        shutil.rmtree(root.parents[0], ignore_errors=True)


def test_attach_task_to_session_refreshes_existing_task_snapshot():
    root = Path("artifacts") / f"test_panel_phase7_{uuid.uuid4().hex}" / "panel"
    try:
        s = create_research_session(store_dir=root, name="session_a", description="d1")
        attach_task_to_session(
            store_dir=root,
            session_id=str(s["session_id"]),
            task={
                "task_id": "t_running",
                "task_type": "single_eval",
                "status": "running",
                "params": {"factor_name": "ret_20"},
                "artifact_path": "",
            },
        )
        attach_task_to_session(
            store_dir=root,
            session_id=str(s["session_id"]),
            task={
                "task_id": "t_running",
                "task_type": "single_eval",
                "status": "success",
                "ended_at": "2026-03-20T12:00:00Z",
                "params": {"factor_name": "ret_20", "label_name": "label_fwd_5"},
                "artifact_path": "/tmp/summary.json",
            },
        )
        loaded = load_research_sessions(store_dir=root)
        assert loaded[0]["task_ids"] == ["t_running"]
        assert len(loaded[0]["tasks"]) == 1
        assert loaded[0]["tasks"][0]["status"] == "success"
        assert loaded[0]["tasks"][0]["artifact_path"] == "/tmp/summary.json"
        assert loaded[0]["tasks"][0]["params"]["label_name"] == "label_fwd_5"
    finally:
        shutil.rmtree(root.parents[0], ignore_errors=True)
