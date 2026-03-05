from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.data.adj_factor_builder import build_adj_factor_daily


def parse_args():
    parser = argparse.ArgumentParser(description="Build adj_factor_daily from daily + dividend actions tables")
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--adj_type", choices=["backward", "forward"], default="backward")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="YYYY-MM-DD")
    parser.add_argument("--daily_table", default="daily_quotes_raw")
    parser.add_argument("--actions_table", default="dividend_events_raw")
    parser.add_argument("--calendar_table", default="calendar")
    parser.add_argument("--output_table", default="adj_factor_daily")
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols")
    return parser.parse_args()


def main():
    args = parse_args()
    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    calendar_table = args.calendar_table if args.calendar_table else None
    stats = build_adj_factor_daily(
        mode=args.mode,
        adj_type=args.adj_type,
        start=args.start,
        end=args.end,
        daily_table=args.daily_table,
        actions_table=args.actions_table,
        calendar_table=calendar_table,
        output_table=args.output_table,
        symbols=symbols,
    )
    print("build_adj_factor_daily done")
    for k, v in stats.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
