from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

KEY_COLUMNS = {"trade_date", "ts_code"}

OLD_FACTOR_COLUMNS = {
    "ret_5",
    "ret_20",
    "ret_60",
    "volatility_20",
    "volume_ratio_5_20",
}

NEW_FACTOR_COLUMNS = {
    "ret_1",
    "ret_3",
    "ret_10",
    "ret_120",
    "volatility_5",
    "volatility_10",
    "volatility_60",
    "volume_mean_5",
    "volume_mean_20",
    "volume_std_20",
    "volume_ratio_10_60",
    "price_position_20",
    "price_position_60",
    "price_position_120",
    "amplitude_5",
    "amplitude_20",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit one factor partition columns by key/old/new groups.")
    parser.add_argument("--date", required=True, help="Trade date YYYY-MM-DD.")
    parser.add_argument("--factors-dir", default="data/factors")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    date_str = pd.Timestamp(args.date).strftime("%Y-%m-%d")
    path = Path(args.factors_dir) / f"date={date_str}" / "part-00000.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Factor partition not found: {path}")

    df = pd.read_parquet(path)
    cols = list(df.columns)
    col_set = set(cols)

    key_cols = [c for c in cols if c in KEY_COLUMNS]
    old_cols = [c for c in cols if c in OLD_FACTOR_COLUMNS]
    new_cols = [c for c in cols if c in NEW_FACTOR_COLUMNS]
    other_cols = [c for c in cols if c not in KEY_COLUMNS | OLD_FACTOR_COLUMNS | NEW_FACTOR_COLUMNS]

    print(f"path: {path}")
    print(f"rows: {len(df)}")
    print(f"columns_count: {len(cols)}")
    print("all_columns:")
    for c in cols:
        print(f"  - {c}")

    print("\nkey_columns:")
    for c in key_cols:
        print(f"  - {c}")

    print("\nold_factor_columns_present:")
    for c in old_cols:
        print(f"  - {c}")

    print("\nnew_factor_columns_present:")
    for c in new_cols:
        print(f"  - {c}")

    print("\nother_columns:")
    for c in other_cols:
        print(f"  - {c}")

    print("\ncoverage:")
    print(f"  old_present={len(old_cols)}/{len(OLD_FACTOR_COLUMNS)}")
    print(f"  new_present={len(new_cols)}/{len(NEW_FACTOR_COLUMNS)}")
    print(f"  old_missing={sorted(OLD_FACTOR_COLUMNS - col_set)}")
    print(f"  new_missing={sorted(NEW_FACTOR_COLUMNS - col_set)}")


if __name__ == "__main__":
    main()
