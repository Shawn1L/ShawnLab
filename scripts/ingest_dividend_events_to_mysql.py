from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.data.ingest_dividend_events_to_mysql import build_dividend_events_raw


def parse_args():
    parser = argparse.ArgumentParser(description="Ingest Baostock dividend events into MySQL")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--start_year", type=int, default=None)
    parser.add_argument("--end_year", type=int, default=None)
    parser.add_argument("--year_type", choices=["operate", "report"], default="operate")
    parser.add_argument("--table_name", default="dividend_events_raw")
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols")
    parser.add_argument("--max_symbols", type=int, default=0)
    parser.add_argument("--lookback_years", type=int, default=3)
    parser.add_argument("--workers", type=int, default=1, help="Concurrent process workers for symbol-year fetch")
    parser.add_argument("--query_retries", type=int, default=2)
    parser.add_argument("--retry_wait", type=float, default=1.5)
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--no_resume", action="store_true")
    parser.add_argument("--checkpoint_table", default="dividend_events_checkpoint")
    parser.add_argument("--reset_checkpoint", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    stats = build_dividend_events_raw(
        mode=args.mode,
        start_year=args.start_year,
        end_year=args.end_year,
        year_type=args.year_type,
        table_name=args.table_name,
        symbols=symbols,
        max_symbols=args.max_symbols,
        lookback_years=args.lookback_years,
        workers=args.workers,
        query_retries=args.query_retries,
        retry_wait=args.retry_wait,
        resume=False if args.no_resume else bool(args.resume),
        checkpoint_table=args.checkpoint_table,
        reset_checkpoint=bool(args.reset_checkpoint),
    )
    print("build_dividend_events_raw done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
