from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.backtest.datafeed import BacktestDataFeed  # noqa: E402
from qfrf.backtest.engine import BacktestConfig, BacktestEngine  # noqa: E402
from qfrf.backtest.strategy import TopKFactorStrategy  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run daily TopK factor backtest.")
    parser.add_argument("--start", required=True, help="Backtest start date (YYYY-MM-DD).")
    parser.add_argument("--end", required=True, help="Backtest end date (YYYY-MM-DD).")
    parser.add_argument("--factor_name", required=True, help="Factor column from data/factors partitions.")
    parser.add_argument("--label_name", default="", help="Research label context for linkage.")
    parser.add_argument("--n_quantiles", type=int, default=0, help="Research quantile context for linkage.")
    parser.add_argument("--preprocessing_hash", default="", help="Research preprocessing context hash for linkage.")
    parser.add_argument("--k", required=True, type=int, help="TopK count.")
    parser.add_argument("--rebalance_freq", default="daily", choices=["daily", "weekly"])
    parser.add_argument("--out_dir", required=True, help="Output directory for backtest artifacts.")
    parser.add_argument("--benchmark", default="", help="Benchmark code or benchmark csv filename.")
    parser.add_argument("--ascending", action="store_true", help="Use ascending rank when selecting TopK.")
    parser.add_argument("--initial_cash", type=float, default=1_000_000.0)
    parser.add_argument("--min_history", type=int, default=60)
    parser.add_argument("--include_st", action="store_true", help="Include ST stocks in signal universe.")
    parser.add_argument("--allow_suspended", action="store_true", help="Include suspended stocks in signal universe.")
    parser.add_argument("--commission_rate", type=float, default=0.0003)
    parser.add_argument("--stamp_tax_rate", type=float, default=0.001)
    parser.add_argument("--slippage_bps", type=float, default=5.0)
    parser.add_argument("--max_position_weight", type=float, default=1.0)
    parser.add_argument("--processed_dir", default="data/processed")
    parser.add_argument("--factors_dir", default="data/factors")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    datafeed = BacktestDataFeed(processed_dir=args.processed_dir, factors_dir=args.factors_dir)
    strategy = TopKFactorStrategy(
        factor_name=args.factor_name,
        k=int(args.k),
        rebalance_freq=args.rebalance_freq,
        ascending=bool(args.ascending),
    )
    config = BacktestConfig(
        start=args.start,
        end=args.end,
        out_dir=args.out_dir,
        benchmark=args.benchmark or None,
        initial_cash=float(args.initial_cash),
        min_history=int(args.min_history),
        exclude_st=not bool(args.include_st),
        require_trading=not bool(args.allow_suspended),
        commission_rate=float(args.commission_rate),
        stamp_tax_rate=float(args.stamp_tax_rate),
        slippage_bps=float(args.slippage_bps),
        max_position_weight=float(args.max_position_weight),
    )
    engine = BacktestEngine(datafeed=datafeed, strategy=strategy, config=config)
    summary = engine.run()
    summary["label_name"] = str(args.label_name or "")
    summary["n_quantiles"] = int(args.n_quantiles or 0)
    summary["preprocessing_hash"] = str(args.preprocessing_hash or "")
    summary_path = Path(args.out_dir) / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"outputs: {Path(args.out_dir).resolve()}")


if __name__ == "__main__":
    main()
