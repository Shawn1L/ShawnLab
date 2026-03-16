from __future__ import annotations

import pandas as pd
import pytest

from qfrf.factors.interface import merge_factors_with_labels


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

