from __future__ import annotations

from pathlib import Path
import uuid

import pandas as pd

from qfrf.research.base import evaluate_factor
from qfrf.research.report import write_evaluation_artifacts


def _write_partition(root: Path, trade_date: str, df: pd.DataFrame) -> None:
    p = root / f"date={trade_date}" / "part-00000.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p, index=False)


def _tmp_root() -> Path:
    root = Path("artifacts") / f"test_research_{uuid.uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_evaluate_factor_end_to_end():
    tmp_root = _tmp_root()
    factors_dir = tmp_root / "factors"
    labels_dir = tmp_root / "labels"

    d1 = "2025-01-02"
    d2 = "2025-01-03"

    factor_1 = pd.DataFrame(
        {
            "trade_date": [d1, d1, d1, d1],
            "ts_code": ["a", "b", "c", "d"],
            "ret_20": [1.0, 2.0, 3.0, 4.0],
        }
    )
    factor_2 = pd.DataFrame(
        {
            "trade_date": [d2, d2, d2, d2],
            "ts_code": ["a", "b", "c", "d"],
            "ret_20": [2.0, 1.0, 4.0, 3.0],
        }
    )
    label_1 = pd.DataFrame(
        {
            "trade_date": [d1, d1, d1, d1],
            "ts_code": ["a", "b", "c", "d"],
            "label_fwd_5": [1.0, 2.0, 3.0, 4.0],
        }
    )
    label_2 = pd.DataFrame(
        {
            "trade_date": [d2, d2, d2, d2],
            "ts_code": ["a", "b", "c", "d"],
            "label_fwd_5": [2.0, 1.0, 4.0, 3.0],
        }
    )
    _write_partition(factors_dir, d1, factor_1)
    _write_partition(factors_dir, d2, factor_2)
    _write_partition(labels_dir, d1, label_1)
    _write_partition(labels_dir, d2, label_2)

    result = evaluate_factor(
        factors_dir=str(factors_dir),
        labels_dir=str(labels_dir),
        factor_name="ret_20",
        label_name="label_fwd_5",
        start=d1,
        end=d2,
        n_quantiles=2,
        winsorize_method=None,
        standardize=False,
        min_samples_per_day=2,
    )

    assert result.summary["n_days"] == 2
    assert result.summary["valid_days"] == 2
    assert result.summary["ic_valid_days"] == 2
    assert result.summary["coverage_days"] == 2
    assert "mean_ic" in result.summary
    assert result.summary["factor_nan_policy"] == "cross_section_median"
    assert result.summary["label_nan_policy"] == "drop"
    assert result.summary["winsorize_method"] is None
    assert result.summary["standardize"] is False
    assert len(result.daily_ic) == 2
    assert not result.daily_quantile_returns.empty
    assert not result.daily_spread.empty
    assert not result.factor_distribution.empty

    out_dir = tmp_root / "artifacts"
    write_evaluation_artifacts(result=result, start=d1, end=d2, out_dir=out_dir)
    assert (out_dir / "summary.json").exists()
    assert (out_dir / "daily_ic.parquet").exists()
    assert (out_dir / "rolling_ic.parquet").exists()
    assert (out_dir / "daily_quantile_returns.parquet").exists()
    assert (out_dir / "daily_spread.parquet").exists()
    assert (out_dir / "factor_distribution.parquet").exists()
    assert (out_dir / "report.md").exists()
    assert (out_dir / "done.marker").exists()


def test_valid_days_not_overwritten_by_coverage_days():
    tmp_root = _tmp_root()
    factors_dir = tmp_root / "factors"
    labels_dir = tmp_root / "labels"

    d1 = "2025-01-02"
    d2 = "2025-01-03"

    _write_partition(
        factors_dir,
        d1,
        pd.DataFrame({"trade_date": [d1, d1, d1], "ts_code": ["a", "b", "c"], "ret_20": [1.0, 2.0, 3.0]}),
    )
    _write_partition(
        factors_dir,
        d2,
        pd.DataFrame({"trade_date": [d2], "ts_code": ["a"], "ret_20": [1.0]}),
    )
    _write_partition(
        labels_dir,
        d1,
        pd.DataFrame({"trade_date": [d1, d1, d1], "ts_code": ["a", "b", "c"], "label_fwd_5": [1.0, 2.0, 3.0]}),
    )
    _write_partition(
        labels_dir,
        d2,
        pd.DataFrame({"trade_date": [d2], "ts_code": ["a"], "label_fwd_5": [1.0]}),
    )

    result = evaluate_factor(
        factors_dir=str(factors_dir),
        labels_dir=str(labels_dir),
        factor_name="ret_20",
        label_name="label_fwd_5",
        start=d1,
        end=d2,
        n_quantiles=2,
        winsorize_method=None,
        standardize=False,
        min_samples_per_day=2,
    )

    assert result.summary["coverage_days"] == 2
    assert result.summary["valid_days"] == 1
