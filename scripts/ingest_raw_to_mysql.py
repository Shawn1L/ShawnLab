from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.data.ingest_raw_to_mysql import build_processed_data


def parse_args():
    parser = argparse.ArgumentParser(description="Fetch data from Baostock and write directly into MySQL.")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD, default today")
    parser.add_argument("--frequency", default="d")
    parser.add_argument("--adjustflag", default="3")
    parser.add_argument("--daily_symbols", default=None, help="Comma-separated list, default auto all-stock")
    parser.add_argument(
        "--benchmark_symbols",
        default="sh.000001,sh.000300,sh.000852,sz.399006",
        help="Comma-separated list",
    )
    parser.add_argument("--max_symbols", type=int, default=0, help="Limit symbols for testing")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent workers for symbol fetch")
    parser.add_argument("--login_retries", type=int, default=3)
    parser.add_argument("--retry_wait", type=float, default=2.0)
    parser.add_argument("--query_retries", type=int, default=2, help="Retries per symbol query")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.workers and args.workers > 1:
        print("workers>1 is disabled for Baostock stability; fallback to serial mode (workers=1).")
        args.workers = 1
    daily_symbols = [s.strip() for s in args.daily_symbols.split(",") if s.strip()] if args.daily_symbols else None
    benchmark_symbols = [s.strip() for s in args.benchmark_symbols.split(",") if s.strip()]

    stats = build_processed_data(
        mode=args.mode,
        start=args.start,
        end=args.end,
        frequency=args.frequency,
        adjustflag=args.adjustflag,
        daily_symbols=daily_symbols,
        benchmark_symbols=benchmark_symbols,
        max_symbols=args.max_symbols,
        workers=args.workers,
        login_retries=args.login_retries,
        retry_wait=args.retry_wait,
        query_retries=args.query_retries,
    )

    print("build_processed_data done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
