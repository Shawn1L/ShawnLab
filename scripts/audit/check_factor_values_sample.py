from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_FACTORS = ["ret_120", "price_position_120", "amplitude_20"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sample-check key new factor value quality for one trade date.")
    parser.add_argument("--date", required=True, help="Trade date YYYY-MM-DD.")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--sample-size", type=int, default=300, help="Random sample rows per factor; <=0 means full rows.")
    parser.add_argument("--random-state", type=int, default=42)
    return parser.parse_args()


def _summarize_factor(series: pd.Series, name: str) -> dict[str, object]:
    s = pd.to_numeric(series, errors="coerce")
    finite = s[np.isfinite(s)]
    if finite.empty:
        return {
            "factor": name,
            "count": int(len(s)),
            "missing_ratio": float(s.isna().mean()),
            "inf_count": int(np.isinf(s).sum()),
            "message": "all values are NaN/Inf after coercion",
        }

    q01 = float(finite.quantile(0.01))
    q05 = float(finite.quantile(0.05))
    q50 = float(finite.quantile(0.50))
    q95 = float(finite.quantile(0.95))
    q99 = float(finite.quantile(0.99))
    q25 = float(finite.quantile(0.25))
    q75 = float(finite.quantile(0.75))
    iqr = q75 - q25
    low_cut = q25 - 5.0 * iqr
    high_cut = q75 + 5.0 * iqr
    outlier_count = int(((finite < low_cut) | (finite > high_cut)).sum()) if iqr > 0 else 0

    rules = {}
    if name == "ret_120":
        rules["lt_minus_1_count"] = int((finite < -1.0).sum())
    elif name == "price_position_120":
        rules["outside_0_1_count"] = int(((finite < 0.0) | (finite > 1.0)).sum())
    elif name == "amplitude_20":
        rules["negative_count"] = int((finite < 0.0).sum())

    return {
        "factor": name,
        "count": int(len(s)),
        "finite_count": int(len(finite)),
        "missing_ratio": float(s.isna().mean()),
        "inf_count": int(np.isinf(s).sum()),
        "min": float(finite.min()),
        "max": float(finite.max()),
        "mean": float(finite.mean()),
        "std": float(finite.std()),
        "q01": q01,
        "q05": q05,
        "q50": q50,
        "q95": q95,
        "q99": q99,
        "iqr5_outlier_count": outlier_count,
        "iqr5_low_cut": float(low_cut),
        "iqr5_high_cut": float(high_cut),
        "rules": rules,
    }


def main() -> None:
    args = parse_args()
    date_str = pd.Timestamp(args.date).strftime("%Y-%m-%d")
    path = Path(args.factors_dir) / f"date={date_str}" / "part-00000.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Factor partition not found: {path}")

    df = pd.read_parquet(path)
    missing_cols = [c for c in REQUIRED_FACTORS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Partition missing required factor columns: {missing_cols}")

    if int(args.sample_size) > 0 and len(df) > int(args.sample_size):
        sample_df = df.sample(n=int(args.sample_size), random_state=int(args.random_state)).copy()
    else:
        sample_df = df.copy()

    print(f"path: {path}")
    print(f"rows_total: {len(df)}")
    print(f"rows_sampled: {len(sample_df)}")

    for factor in REQUIRED_FACTORS:
        stats = _summarize_factor(sample_df[factor], factor)
        print(f"\n[{factor}]")
        for k, v in stats.items():
            if k == "factor":
                continue
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
