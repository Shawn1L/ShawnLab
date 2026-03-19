from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

import pandas as pd

from qfrf.research.types import FactorEvaluationResult


def _load_module():
    script_path = Path("scripts/evaluate_factor_range.py").resolve()
    module_name = f"test_evaluate_factor_range_script_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_evaluate_factor_range_writes_summary(monkeypatch):
    module = _load_module()

    def _fake_eval(**kwargs):
        factor_name = kwargs["factor_name"]
        return FactorEvaluationResult(
            factor_name=factor_name,
            label_name=kwargs["label_name"],
            summary={
                "mean_ic": 0.1,
                "mean_rank_ic": 0.11,
                "ic_ir": 0.5,
                "rank_ic_ir": 0.55,
                "spread_mean": 0.02,
                "spread_ir": 0.3,
                "monotonicity_score": 0.8,
                "valid_days": 10,
                "avg_daily_coverage": 0.9,
            },
            daily_ic=pd.DataFrame(),
            rolling_ic=pd.DataFrame(),
            daily_quantile_returns=pd.DataFrame(),
            daily_spread=pd.DataFrame(),
            factor_distribution=pd.DataFrame(),
        )

    monkeypatch.setattr(module, "evaluate_factor", _fake_eval)
    monkeypatch.setattr(module, "write_evaluation_artifacts", lambda **kwargs: None)

    tmp_root = Path("artifacts") / f"test_research_script_{uuid.uuid4().hex}"
    tmp_root.mkdir(parents=True, exist_ok=True)
    out_dir = tmp_root / "research_batch"
    argv = [
        "evaluate_factor_range.py",
        "--start",
        "2025-01-01",
        "--end",
        "2025-01-31",
        "--factors-dir",
        str(tmp_root / "factors"),
        "--labels-dir",
        str(tmp_root / "labels"),
        "--factor-names",
        "ret_5,ret_10",
        "--label-name",
        "label_fwd_5",
        "--out-dir",
        str(out_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    module.main()

    summary_path = out_dir / "factor_summary.csv"
    assert summary_path.exists()
    got = pd.read_csv(summary_path)
    assert list(got["factor_name"]) == ["ret_5", "ret_10"]
