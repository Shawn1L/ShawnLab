from __future__ import annotations

from qfrf.backtest.risk import PortfolioConstraints


def test_constraints_clip_and_renormalize():
    c = PortfolioConstraints(max_position_weight=0.4)
    out = c.apply({"a": 0.8, "b": 0.2})
    assert round(out["a"], 6) == round(0.4 / 0.6, 6)
    assert round(out["b"], 6) == round(0.2 / 0.6, 6)
