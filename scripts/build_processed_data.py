from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.common.logging import init_logger
from qfrf.data.build import build_processed_data


def parse_args():
    parser = argparse.ArgumentParser(description="Build processed parquet data layer.")
    parser.add_argument("--raw_dir", default="data", help="Raw data root directory")
    parser.add_argument("--out_dir", default="data/processed", help="Processed output directory")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers for CSV reading")
    parser.add_argument("--start", default=None, help="Optional start date, e.g. 2018-01-01")
    parser.add_argument("--end", default=None, help="Optional end date, e.g. 2026-12-31")
    return parser.parse_args()


def main():
    args = parse_args()
    logger = init_logger("qfrf.data.build.cli")

    raw_root = Path(args.raw_dir)
    raw_daily_dir = raw_root / "data_daily"
    benchmarks_dir = raw_root / "benchmarks"
    out_dir = Path(args.out_dir)

    start_time = time.time()
    stats = build_processed_data(
        raw_daily_dir=raw_daily_dir,
        benchmarks_dir=benchmarks_dir,
        out_dir=out_dir,
        workers=args.workers,
        start=args.start,
        end=args.end,
    )
    elapsed = time.time() - start_time

    print("build_processed_data done")
    print(f"elapsed_seconds: {elapsed:.3f}")
    print(f"input_files: {stats['input_files']}")
    print(f"input_rows: {stats['input_rows']}")
    print(f"output_rows: {stats['output_rows']}")
    print(f"dropped_bad_rows: {stats['dropped_bad_rows']}")
    print(f"duplicated_rows: {stats['duplicated_rows']}")
    print(f"min_date: {stats['min_date']}")
    print(f"max_date: {stats['max_date']}")
    print(f"unique_symbols: {stats['unique_symbols']}")
    print(f"output_daily_by_date: {out_dir / 'daily_by_date'}")
    print(f"output_calendar: {out_dir / 'calendar.parquet'}")
    print(f"output_universe: {out_dir / 'universe'}")
    logger.info("Build finished successfully")


if __name__ == "__main__":
    main()

