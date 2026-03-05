from __future__ import annotations

import numpy as np
import pandas as pd

from qfrf.data.adj_factor_builder import (
    compute_backward_adj_factor,
    compute_forward_adj_factor,
    normalize_actions_df,
)


def _sample_daily() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
            "code": ["sh.600000"] * 5,
            "preclose": [10.0, 10.0, 10.0, 9.0, 12.0],
        }
    )


def test_normalize_actions_baostock_columns():
    raw = pd.DataFrame(
        {
            "code": ["sh.600000", "sh.600000"],
            "dividOperateDate": ["2024-01-03", "2024-01-03"],
            "dividCashPsBeforeTax": [0.5, 0.5],
            "dividStocksPs": [0.05, 0.05],
        }
    )
    out = normalize_actions_df(raw)
    assert len(out) == 1
    row = out.iloc[0]
    assert row["code"] == "sh.600000"
    assert pd.Timestamp(row["ex_date"]).strftime("%Y-%m-%d") == "2024-01-03"
    assert np.isclose(float(row["cash_div"]), 1.0)
    assert np.isclose(float(row["stock_ratio"]), 0.1)


def test_backward_adj_factor():
    daily = _sample_daily()
    actions = pd.DataFrame(
        {
            "code": ["sh.600000"],
            "ex_date": ["2024-01-03"],
            "cash_dividend": [1.0],
            "stock_dividend": [0.1],
        }
    )

    out = compute_backward_adj_factor(daily_df=daily, actions_df=actions, base_factor=1.0)
    vals = out["adj_factor"].to_numpy(dtype=float)

    expected_step = 1.0 / ((10.0 - 1.0) / (10.0 * 1.1))
    expected = np.array([1.0, 1.0, expected_step, expected_step, expected_step])
    assert np.allclose(vals, expected, atol=1e-10)


def test_forward_adj_factor_latest_anchor_and_incremental_backfill_equivalence():
    daily = _sample_daily()

    actions = pd.DataFrame(
        {
            "code": ["sh.600000", "sh.600000"],
            "ex_date": ["2024-01-03", "2024-01-05"],
            "cash_dividend": [1.0, 0.0],
            "stock_dividend": [0.1, 0.2],
        }
    )

    full_hfq = compute_backward_adj_factor(daily_df=daily, actions_df=actions, base_factor=1.0)
    assert np.isclose(float(full_hfq.iloc[-1]["adj_factor"]), float(full_hfq["adj_factor"].max()))

    inc_slice = daily[daily["date"] >= "2024-01-04"].copy()
    inc_actions = actions[actions["ex_date"] >= "2024-01-04"].copy()
    base = float(full_hfq.loc[full_hfq["date"] == "2024-01-03", "adj_factor"].iloc[0])
    inc_hfq = compute_backward_adj_factor(daily_df=inc_slice, actions_df=inc_actions, base_factor=base)

    merged = full_hfq.merge(inc_hfq, on=["date", "code"], suffixes=("_full", "_inc"))
    merged = merged[merged["date"] >= "2024-01-04"]
    assert np.allclose(merged["adj_factor_full"].to_numpy(), merged["adj_factor_inc"].to_numpy(), atol=1e-10)

    qfq = compute_forward_adj_factor(daily_df=daily, actions_df=actions)
    assert np.isclose(float(qfq.iloc[-1]["adj_factor"]), 1.0, atol=1e-12)


def test_backward_adj_factor_accepts_pre_normalized_actions():
    daily = _sample_daily()
    normalized_actions = pd.DataFrame(
        {
            "code": ["sh.600000"],
            "ex_date": ["2024-01-03"],
            "cash_div": [1.0],
            "stock_ratio": [0.1],
            "rights_ratio": [0.0],
            "rights_price": [0.0],
        }
    )
    out = compute_backward_adj_factor(daily_df=daily, actions_df=normalized_actions, base_factor=1.0)
    assert float(out["adj_factor"].max()) > 1.0
