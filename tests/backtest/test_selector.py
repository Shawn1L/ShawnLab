from __future__ import annotations

import pandas as pd

from qfrf.backtest.selector import TopKSelector


def test_topk_selector_descending():
    scores = pd.DataFrame(
        {
            "ts_code": ["a", "b", "c", "d"],
            "score": [1.2, 3.0, 2.5, 0.1],
        }
    )
    out = TopKSelector(k=2, ascending=False).select(scores)
    assert out["ts_code"].tolist() == ["b", "c"]
    assert out["weight"].tolist() == [0.5, 0.5]


def test_topk_selector_ascending():
    scores = pd.DataFrame(
        {
            "ts_code": ["a", "b", "c"],
            "score": [1.0, -1.0, 0.2],
        }
    )
    out = TopKSelector(k=2, ascending=True).select(scores)
    assert out["ts_code"].tolist() == ["b", "c"]
