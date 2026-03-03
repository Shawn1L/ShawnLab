from __future__ import annotations

import random
from pathlib import Path
import sys

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.common.config import load_configs
from qfrf.common.logging import init_logger
from qfrf.data.schema import normalize_df


def main() -> None:
    logger = init_logger("qfrf.healthcheck")
    cfg = load_configs()

    raw_dir = cfg.get("raw_dir", "data")
    processed_dir = cfg.get("processed_dir", "data/processed")
    daily_raw_dir = cfg.get("daily_raw_dir", "data/data_daily")
    benchmarks_dir = cfg.get("benchmarks_dir", "data/benchmarks")

    print(f"raw_dir: {raw_dir}")
    print(f"processed_dir: {processed_dir}")
    print(f"daily_raw_dir: {daily_raw_dir}")
    print(f"benchmarks_dir: {benchmarks_dir}")

    csv_dir = Path(daily_raw_dir)
    if not csv_dir.exists():
        logger.warning("daily_raw_dir does not exist: %s", csv_dir)
        return

    csv_files = sorted(csv_dir.glob("*.csv"))
    if not csv_files:
        logger.warning("No CSV found under %s", csv_dir)
        return

    sample_size = min(len(csv_files), random.randint(1, 3))
    sampled = random.sample(csv_files, sample_size)

    print("")
    print(f"sampled_files: {sample_size}")
    for path in sampled:
        df_raw = pd.read_csv(path)
        df = normalize_df(df_raw)

        date_min = df["date"].min() if "date" in df.columns else None
        date_max = df["date"].max() if "date" in df.columns else None

        print(f"\n[{path.name}]")
        print(f"rows: {len(df)}")
        print(f"columns: {list(df.columns)}")
        print(f"dtypes: {df.dtypes.astype(str).to_dict()}")
        print(f"date_range: {date_min} -> {date_max}")


if __name__ == "__main__":
    main()
