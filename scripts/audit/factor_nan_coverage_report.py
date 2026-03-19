from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.factors.reporting import collect_factor_nan_coverage_report  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate factor NaN coverage report over a date range.")
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--factor-columns", default=None, help="Comma-separated factor columns. Default: infer from partitions.")
    parser.add_argument("--stable-null-ratio-threshold", type=float, default=0.05)
    parser.add_argument("--stable-consecutive-dates", type=int, default=20)
    parser.add_argument("--out-json", default="artifacts/reports/factor_nan_coverage_report.json")
    parser.add_argument("--out-csv", default="artifacts/reports/factor_nan_coverage_report.csv")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    factor_columns = None
    if args.factor_columns:
        factor_columns = [x.strip() for x in str(args.factor_columns).split(",") if x.strip()]

    report = collect_factor_nan_coverage_report(
        start=args.start,
        end=args.end,
        factors_dir=args.factors_dir,
        factor_columns=factor_columns,
        stable_null_ratio_threshold=float(args.stable_null_ratio_threshold),
        stable_consecutive_dates=int(args.stable_consecutive_dates),
    )

    out_json = Path(args.out_json)
    out_csv = Path(args.out_csv)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    factor_rows = []
    for factor_name, meta in sorted(report["factors"].items()):
        row = {"factor_name": factor_name}
        row.update(meta)
        factor_rows.append(row)
    pd.DataFrame(factor_rows).to_csv(out_csv, index=False, encoding="utf-8-sig")

    print(f"report_json: {out_json}")
    print(f"report_csv: {out_csv}")
    print("factor_summary:")
    for row in factor_rows:
        print(
            f"  {row['factor_name']}: first_present={row['first_present_date']} "
            f"first_non_nan={row['first_non_nan_date']} stable={row['stable_available_date']}"
        )


if __name__ == "__main__":
    main()
