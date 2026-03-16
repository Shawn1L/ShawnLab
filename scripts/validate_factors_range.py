from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.factors import collect_range_reports, write_range_reports  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate factor partitions for a date range.")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD.")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD.")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--factor-columns", default=None, help="Comma-separated subset.")
    parser.add_argument("--min-daily-count", type=int, default=None)
    parser.add_argument("--null-ratio-threshold", type=float, default=0.6)
    parser.add_argument("--strict", action="store_true", help="Fail if any date partition is missing.")
    parser.add_argument("--out-dir", default="artifacts/reports")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    factor_columns = None
    if args.factor_columns:
        factor_columns = [s.strip() for s in args.factor_columns.split(",") if s.strip()]

    report = collect_range_reports(
        start=args.start,
        end=args.end,
        factors_dir=args.factors_dir,
        factor_columns=factor_columns,
        min_daily_count=args.min_daily_count,
        null_ratio_threshold=float(args.null_ratio_threshold),
        strict=bool(args.strict),
    )

    safe_start = args.start.replace("-", "")
    safe_end = args.end.replace("-", "")
    json_path = Path(args.out_dir) / f"factors_validation_{safe_start}_{safe_end}.json"
    md_path = Path(args.out_dir) / f"factors_validation_{safe_start}_{safe_end}.md"
    out_json, out_md = write_range_reports(report, out_json=json_path, out_md=md_path)
    s = report["summary"]
    print(
        f"range validation done: validated_dates={s['validated_dates']} "
        f"missing_dates={len(s['missing_dates'])} warning_dates={s['warning_dates']}"
    )
    print(f"json: {out_json}")
    print(f"md: {out_md}")


if __name__ == "__main__":
    main()

