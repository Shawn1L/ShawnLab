from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pandas as pd

from qfrf.panel.params import (
    available_param_options,
    build_missing_result_hint,
    build_task_param_context,
    find_matching_results,
    validate_task_params,
)


def _rows():
    return [
        {
            "result_id": "r_new",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "n_quantiles": 10,
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "preprocessing_hash": "abc",
            "generated_at": "2026-03-20T10:00:00Z",
        },
        {
            "result_id": "r_old",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "n_quantiles": 10,
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "preprocessing_hash": "abc",
            "generated_at": "2026-03-19T10:00:00Z",
        },
        {
            "result_id": "r_other",
            "factor_name": "ret_10",
            "label_name": "label_fwd_10",
            "n_quantiles": 5,
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "preprocessing_hash": "xyz",
            "generated_at": "2026-03-20T11:00:00Z",
        },
    ]


def test_available_param_options():
    out = available_param_options(_rows())
    assert out["factor_name"] == ["ret_10", "ret_20"]
    assert out["label_name"] == ["label_fwd_10", "label_fwd_5"]
    assert out["n_quantiles"] == [5, 10]
    assert out["preprocessing_hash"] == ["abc", "xyz"]


def test_find_matching_results_prefers_latest():
    out = find_matching_results(
        _rows(),
        factor_name="ret_20",
        label_name="label_fwd_5",
        n_quantiles=10,
        start_date="2025-01-01",
        end_date="2025-01-31",
        preprocessing_hash="abc",
    )
    assert out[0]["result_id"] == "r_new"
    assert out[1]["result_id"] == "r_old"


def test_build_missing_result_hint():
    hint = build_missing_result_hint(
        factor_name="ret_20",
        label_name="label_fwd_5",
        start_date="2025-01-01",
        end_date="2025-01-31",
        n_quantiles=10,
    )
    assert "evaluate_factor.py" in hint
    assert "--factor-name ret_20" in hint


def test_build_task_param_context_independent_of_result_index():
    root = Path("artifacts") / f"test_panel_params_{uuid.uuid4().hex}"
    factors_dir = root / "factors"
    labels_dir = root / "labels"
    try:
        (factors_dir / "date=2025-01-02").mkdir(parents=True, exist_ok=True)
        (labels_dir / "date=2025-01-02").mkdir(parents=True, exist_ok=True)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-02"],
                "ts_code": ["000001.SZ"],
                "ret_10": [1.0],
                "ret_20": [2.0],
            }
        ).to_parquet(factors_dir / "date=2025-01-02" / "part-00000.parquet", index=False)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-02"],
                "ts_code": ["000001.SZ"],
                "label_fwd_5": [0.1],
            }
        ).to_parquet(labels_dir / "date=2025-01-02" / "part-00000.parquet", index=False)

        ctx = build_task_param_context(factors_dir=factors_dir, labels_dir=labels_dir, default_n_quantiles=10)
        assert "ret_10" in ctx["available_factors"]
        assert "label_fwd_5" in ctx["available_labels"]
        assert ctx["default_start_date"] == "2025-01-02"
        assert ctx["default_end_date"] == "2025-01-02"
        assert int(ctx["default_n_quantiles"]) == 10
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_build_task_param_context_discovers_columns_from_multiple_partitions():
    root = Path("artifacts") / f"test_panel_params_{uuid.uuid4().hex}"
    factors_dir = root / "factors"
    labels_dir = root / "labels"
    try:
        (factors_dir / "date=2025-01-02").mkdir(parents=True, exist_ok=True)
        (factors_dir / "date=2025-01-03").mkdir(parents=True, exist_ok=True)
        (labels_dir / "date=2025-01-02").mkdir(parents=True, exist_ok=True)
        (labels_dir / "date=2025-01-03").mkdir(parents=True, exist_ok=True)

        pd.DataFrame(
            {
                "trade_date": ["2025-01-02"],
                "ts_code": ["000001.SZ"],
                "ret_old_only": [1.0],
            }
        ).to_parquet(factors_dir / "date=2025-01-02" / "part-00000.parquet", index=False)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-03"],
                "ts_code": ["000001.SZ"],
                "ret_new_only": [1.0],
            }
        ).to_parquet(factors_dir / "date=2025-01-03" / "part-00000.parquet", index=False)

        pd.DataFrame(
            {
                "trade_date": ["2025-01-02"],
                "ts_code": ["000001.SZ"],
                "label_old_only": [0.1],
            }
        ).to_parquet(labels_dir / "date=2025-01-02" / "part-00000.parquet", index=False)
        pd.DataFrame(
            {
                "trade_date": ["2025-01-03"],
                "ts_code": ["000001.SZ"],
                "label_new_only": [0.1],
            }
        ).to_parquet(labels_dir / "date=2025-01-03" / "part-00000.parquet", index=False)

        ctx = build_task_param_context(factors_dir=factors_dir, labels_dir=labels_dir)
        assert "ret_old_only" in ctx["available_factors"]
        assert "ret_new_only" in ctx["available_factors"]
        assert "label_old_only" in ctx["available_labels"]
        assert "label_new_only" in ctx["available_labels"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_build_task_param_context_returns_reasons_when_no_data():
    root = Path("artifacts") / f"test_panel_params_{uuid.uuid4().hex}"
    factors_dir = root / "factors"
    labels_dir = root / "labels"
    try:
        ctx = build_task_param_context(factors_dir=factors_dir, labels_dir=labels_dir)
        assert isinstance(ctx["empty_reasons"], list)
        assert ctx["empty_reasons"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_validate_task_params_rejects_invalid_values():
    ctx = {
        "available_factors": ["ret_10"],
        "available_labels": ["label_fwd_5"],
    }
    errors = validate_task_params(
        ctx,
        factor_name="ret_999",
        label_name="label_x",
        start_date="2025-02-01",
        end_date="2025-01-01",
        n_quantiles=1,
    )
    assert any("非法因子" in e for e in errors)
    assert any("非法标签" in e for e in errors)
    assert any("时间区间非法" in e for e in errors)
    assert any("分组数非法" in e for e in errors)


def test_validate_task_params_rejects_out_of_available_date_range():
    ctx = {
        "available_factors": ["ret_10"],
        "available_labels": ["label_fwd_5"],
        "available_start_date": "2025-01-01",
        "available_end_date": "2025-01-31",
    }
    errors = validate_task_params(
        ctx,
        factor_name="ret_10",
        label_name="label_fwd_5",
        start_date="2024-12-01",
        end_date="2025-01-31",
        n_quantiles=10,
    )
    assert any("超出可用数据范围" in e for e in errors)


def test_validate_task_params_blocks_when_discovery_unavailable():
    ctx = {
        "available_factors": [],
        "available_labels": [],
        "available_start_date": "",
        "available_end_date": "",
    }
    errors = validate_task_params(
        ctx,
        factor_name="any_factor",
        label_name="any_label",
        start_date="2025-01-01",
        end_date="2025-01-31",
        n_quantiles=10,
    )
    assert any("可用因子资源为空" in e for e in errors)
    assert any("可用标签资源为空" in e for e in errors)
    assert any("缺少可用数据区间" in e for e in errors)
