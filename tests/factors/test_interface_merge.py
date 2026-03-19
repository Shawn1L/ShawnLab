from __future__ import annotations

import pandas as pd
import pytest

from qfrf.factors.interface import merge_factors_with_labels, prepare_research_dataset


def test_merge_factors_with_labels_contract():
    factor_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["sh.600000", "sz.000001"],
            "ret_5": [0.01, -0.02],
        }
    )
    label_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["sh.600000", "sz.000001"],
            "label_fwd_5": [0.03, -0.01],
            "label_fwd_10": [0.05, -0.02],
        }
    )

    merged = merge_factors_with_labels(
        factor_df=factor_df,
        label_df=label_df,
        label_columns=["label_fwd_5"],
        how="inner",
    )
    assert list(merged.columns) == ["trade_date", "ts_code", "ret_5", "label_fwd_5"]
    assert len(merged) == 2


def test_merge_factors_with_labels_rejects_duplicate_keys():
    factor_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["sh.600000", "sh.600000"],
            "ret_5": [0.01, 0.02],
        }
    )
    label_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10"],
            "ts_code": ["sh.600000"],
            "label_fwd_5": [0.03],
        }
    )
    with pytest.raises(ValueError, match="duplicated keys"):
        merge_factors_with_labels(factor_df=factor_df, label_df=label_df)


def test_prepare_research_dataset_fills_cross_section_median_and_drops_nan_labels():
    factor_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10", "2025-01-10"],
            "ts_code": ["a", "b", "c"],
            "ret_5": [0.01, None, 0.03],
            "price_position_120": [None, None, 0.9],
        }
    )
    label_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10", "2025-01-10"],
            "ts_code": ["a", "b", "c"],
            "label_fwd_5": [0.1, None, 0.3],
        }
    )

    out = prepare_research_dataset(
        factor_df=factor_df,
        label_df=label_df,
        factor_columns=["ret_5"],
        label_columns=["label_fwd_5"],
        factor_nan_policy="cross_section_median",
        label_nan_policy="drop",
    )
    assert list(out["ts_code"]) == ["a", "c"]
    assert out["ret_5"].isna().sum() == 0
    assert out["label_fwd_5"].isna().sum() == 0


def test_prepare_research_dataset_drop_factor_nan():
    factor_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["a", "b"],
            "ret_5": [0.01, None],
        }
    )
    label_df = pd.DataFrame(
        {
            "trade_date": ["2025-01-10", "2025-01-10"],
            "ts_code": ["a", "b"],
            "label_fwd_5": [0.1, 0.2],
        }
    )

    out = prepare_research_dataset(
        factor_df=factor_df,
        label_df=label_df,
        factor_columns=["ret_5"],
        label_columns=["label_fwd_5"],
        factor_nan_policy="drop",
        label_nan_policy="drop",
    )
    assert list(out["ts_code"]) == ["a"]
