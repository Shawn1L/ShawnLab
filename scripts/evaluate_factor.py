from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.research import evaluate_factor, write_evaluation_artifacts  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate one factor by IC/RankIC and quantile returns.")
    parser.add_argument("--start", required=True, help="Start date, format YYYY-MM-DD.")
    parser.add_argument("--end", required=True, help="End date, format YYYY-MM-DD.")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--labels-dir", default="data/labels")
    parser.add_argument("--factor-name", required=True)
    parser.add_argument("--label-name", required=True)
    parser.add_argument("--quantiles", type=int, default=10)
    parser.add_argument("--factor-nan-policy", default="cross_section_median", choices=["keep", "drop", "cross_section_median"])
    parser.add_argument("--label-nan-policy", default="drop", choices=["keep", "drop"])
    parser.add_argument("--winsorize-method", default="mad", choices=["none", "mad", "winsor_pct"])
    parser.add_argument("--standardize", action="store_true", default=True)
    parser.add_argument("--no-standardize", action="store_true")
    parser.add_argument("--min-samples-per-day", type=int, default=30)
    parser.add_argument("--out-dir", default=None, help="Default: artifacts/research/{factor}/{label}")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    standardize = False if bool(args.no_standardize) else bool(args.standardize)
    winsorize_method = None if args.winsorize_method == "none" else args.winsorize_method

    result = evaluate_factor(
        factors_dir=args.factors_dir,
        labels_dir=args.labels_dir,
        factor_name=args.factor_name,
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

    out_dir = (
        Path(args.out_dir)
        if args.out_dir
        else Path("artifacts") / "research" / str(args.factor_name) / str(args.label_name)
    )
    write_evaluation_artifacts(
        result=result,
        start=args.start,
        end=args.end,
        out_dir=out_dir,
    )
    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "summary": result.summary,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

