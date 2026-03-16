from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

# This script lives under scripts/audit/, so project root is two levels up.
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.factors.runner import get_required_history_start
from qfrf.factors.panel import load_factor_panel
from qfrf.data.api import get_universe


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check whether amplitude factors will fallback to high/low.")
    parser.add_argument("--date", required=True, help="Trade date YYYY-MM-DD.")
    parser.add_argument("--min-history", type=int, default=121)
    parser.add_argument("--include-st", action="store_true")
    parser.add_argument("--allow-suspended", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    date_str = pd.Timestamp(args.date).strftime("%Y-%m-%d")
    symbols = get_universe(
        date=date_str,
        min_history=int(args.min_history),
        exclude_st=not bool(args.include_st),
        require_trading=not bool(args.allow_suspended),
        mode="previous",
    )
    if not symbols:
        raise ValueError(f"Universe empty on {date_str}")

    start = get_required_history_start(date_str, ["amplitude_20"], mode="previous")
    panel = load_factor_panel(symbols=symbols, start=start, end=date_str)
    use_adj = ("adj_high" in panel.columns) and ("adj_low" in panel.columns)
    fallback_triggered = not use_adj

    print(f"trade_date: {date_str}")
    print(f"symbols: {len(symbols)}")
    print(f"history_start: {start}")
    print(f"panel_rows: {len(panel)}")
    print(f"has_adj_high: {'adj_high' in panel.columns}")
    print(f"has_adj_low: {'adj_low' in panel.columns}")
    print(f"amplitude_fallback_triggered: {fallback_triggered}")
    if use_adj:
        print(f"adj_high_missing_ratio: {float(pd.to_numeric(panel['adj_high'], errors='coerce').isna().mean()):.6f}")
        print(f"adj_low_missing_ratio: {float(pd.to_numeric(panel['adj_low'], errors='coerce').isna().mean()):.6f}")


if __name__ == "__main__":
    main()
