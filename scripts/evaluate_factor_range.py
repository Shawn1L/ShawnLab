from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.research import evaluate_factor, write_evaluation_artifacts  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a list of factors and save one summary table.")
    parser.add_argument("--start", required=True, help="Start date, format YYYY-MM-DD.")
    parser.add_argument("--end", required=True, help="End date, format YYYY-MM-DD.")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--labels-dir", default="data/labels")
    parser.add_argument("--factor-names", required=True, help="Comma-separated factor names.")
    parser.add_argument("--label-name", required=True)
    parser.add_argument("--quantiles", type=int, default=10)
    parser.add_argument("--factor-nan-policy", default="cross_section_median", choices=["keep", "drop", "cross_section_median"])
    parser.add_argument("--label-nan-policy", default="drop", choices=["keep", "drop"])
    parser.add_argument("--winsorize-method", default="mad", choices=["none", "mad", "winsor_pct"])
    parser.add_argument("--standardize", action="store_true", default=True)
    parser.add_argument("--no-standardize", action="store_true")
    parser.add_argument("--min-samples-per-day", type=int, default=30)
    parser.add_argument("--out-dir", default="artifacts/research_batch")
    return parser.parse_args()


def _parse_factors(raw: str) -> list[str]:
    names = [x.strip() for x in str(raw).split(",") if x.strip()]
    if not names:
        raise ValueError("No factor names provided.")
    return names


def main() -> None:
    args = parse_args()
    factors = _parse_factors(args.factor_names)
    standardize = False if bool(args.no_standardize) else bool(args.standardize)
    winsorize_method = None if args.winsorize_method == "none" else args.winsorize_method
    out_root = Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    for factor_name in factors:
        result = evaluate_factor(
            factors_dir=args.factors_dir,
            labels_dir=args.labels_dir,
            factor_name=factor_name,
            label_name=args.label_name,
            start=args.start,
            end=args.end,
            n_quantiles=int(args.quantiles),
            factor_nan_policy=args.factor_nan_policy,
            label_nan_policy=args.label_nan_policy,
            winsorize_method=winsorize_method,
            standardize=standardize,
            min_samples_per_day=int(args.min_samples_per_day),
        )
        factor_dir = out_root / str(factor_name) / str(args.label_name)
        write_evaluation_artifacts(
            result=result,
            start=args.start,
            end=args.end,
            out_dir=factor_dir,
        )
        rows.append(
            {
                "factor_name": factor_name,
                "label_name": args.label_name,
                "mean_ic": result.summary.get("mean_ic"),
                "mean_rank_ic": result.summary.get("mean_rank_ic"),
                "ic_ir": result.summary.get("ic_ir"),
                "rank_ic_ir": result.summary.get("rank_ic_ir"),
                "spread_mean": result.summary.get("spread_mean"),
                "spread_ir": result.summary.get("spread_ir"),
                "monotonicity_score": result.summary.get("monotonicity_score"),
                "ic_valid_days": result.summary.get("ic_valid_days", result.summary.get("valid_days")),
                "coverage_days": result.summary.get("coverage_days"),
                "avg_daily_coverage": result.summary.get("avg_daily_coverage"),
            }
        )

    summary_df = pd.DataFrame(rows)
    summary_path = out_root / "factor_summary.csv"
    summary_df.to_csv(summary_path, index=False, encoding="utf-8-sig")
    print(json.dumps({"out_dir": str(out_root), "summary_path": str(summary_path), "rows": len(summary_df)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
