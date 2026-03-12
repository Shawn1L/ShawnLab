from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.data.export_processed_from_mysql import build_processed_from_mysql


def parse_args():
    parser = argparse.ArgumentParser(description="Build processed parquet artifacts from MySQL source tables.")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--out_dir", default="data/processed")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD")
    parser.add_argument("--min_history", type=int, default=60)
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers for per-date extraction")
    parser.add_argument("--exclude_st", action="store_true", default=True)
    parser.add_argument("--no_exclude_st", action="store_true")
    parser.add_argument("--require_trading", action="store_true", default=True)
    parser.add_argument("--no_require_trading", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    exclude_st = False if args.no_exclude_st else bool(args.exclude_st)
    require_trading = False if args.no_require_trading else bool(args.require_trading)

    stats = build_processed_from_mysql(
        out_dir=args.out_dir,
        mode=args.mode,
        start=args.start,
        end=args.end,
        min_history=args.min_history,
        exclude_st=exclude_st,
        require_trading=require_trading,
        workers=args.workers,
    )
    print("build_processed_from_mysql done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
