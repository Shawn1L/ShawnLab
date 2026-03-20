from __future__ import annotations

from qfrf.panel.params import available_param_options, build_missing_result_hint, find_matching_results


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
