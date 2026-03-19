from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.factors.interface import load_factor_cross_section, prepare_research_dataset  # noqa: E402
from qfrf.labels import build_labels_for_date  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Demo: merge factor cross-section with labels by keys.")
    parser.add_argument("--date", required=True, help="Trade date for factor side (YYYY-MM-DD).")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--labels-dir", default="data/labels")
    parser.add_argument("--horizons", default="5,10")
    parser.add_argument("--build-labels-if-missing", action="store_true")
    parser.add_argument("--factor-nan-policy", default="cross_section_median", choices=["keep", "drop", "cross_section_median"])
    parser.add_argument("--label-nan-policy", default="drop", choices=["keep", "drop"])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    horizons = sorted({int(x.strip()) for x in args.horizons.split(",") if x.strip() and int(x.strip()) > 0})
    if not horizons:
        raise ValueError("No valid horizons selected.")

    label_cols = [f"label_fwd_{h}" for h in horizons]
    factor_df = load_factor_cross_section(trade_date=args.date, out_dir=args.factors_dir)

    label_path = Path(args.labels_dir) / f"date={args.date}" / "part-00000.parquet"
    if not label_path.exists():
        if not args.build_labels_if_missing:
            raise FileNotFoundError(
                f"Label partition not found: {label_path}. Use --build-labels-if-missing to build automatically."
            )
        build_labels_for_date(trade_date=args.date, out_dir=args.labels_dir, horizons=horizons, mode="previous")

    label_df = load_factor_cross_section(trade_date=args.date, out_dir=args.labels_dir, columns=label_cols)
    merged = prepare_research_dataset(
        factor_df=factor_df,
        label_df=label_df,
        factor_columns=[c for c in factor_df.columns if c not in {"trade_date", "ts_code"}],
        label_columns=label_cols,
        how="inner",
        factor_nan_policy=args.factor_nan_policy,
        label_nan_policy=args.label_nan_policy,
    )
    print(
        f"merged date={args.date} factor_rows={len(factor_df)} "
        f"label_rows={len(label_df)} merged_rows={len(merged)} label_cols={label_cols} "
        f"factor_nan_policy={args.factor_nan_policy} label_nan_policy={args.label_nan_policy}"
    )


if __name__ == "__main__":
    main()
