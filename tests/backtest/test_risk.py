from __future__ import annotations

from qfrf.backtest.risk import PortfolioConstraints


def test_constraints_clip_and_keep_hard_cap():
    c = PortfolioConstraints(max_position_weight=0.4)
    out = c.apply({"a": 0.8, "b": 0.2})
    assert out == {"a": 0.4, "b": 0.2}


def test_constraints_single_asset_keeps_cap():
    c = PortfolioConstraints(max_position_weight=0.4)
    out = c.apply({"a": 1.0})
    assert out == {"a": 0.4}
