from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Sequence

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
SCRIPT_DIR = REPO_ROOT / "scripts"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One-click daily update pipeline: ingest -> adj_factor -> processed -> factors -> labels"
    )
    parser.add_argument("--factors", default=None, help="Comma-separated factor names for build_factors.py")
    parser.add_argument("--label-horizons", default=None, help="Comma-separated horizons for build_labels.py")
    parser.add_argument("--factors-dir", default="data/factors")
    parser.add_argument("--labels-dir", default="data/labels")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--chunk-size", type=int, default=20)
    parser.add_argument("--include-st", action="store_true")
    parser.add_argument("--allow-suspended", action="store_true")
    parser.add_argument("--merge-existing-factors", action="store_true")
    parser.add_argument("--no-resume", action="store_true", help="Disable checkpoint resume for factors/labels")
    parser.add_argument("--skip-ingest-raw", action="store_true")
    parser.add_argument("--skip-ingest-dividend", action="store_true")
    parser.add_argument("--skip-adj-factor", action="store_true")
    parser.add_argument("--skip-export-processed", action="store_true")
    parser.add_argument("--skip-factors", action="store_true")
    parser.add_argument("--skip-labels", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def _run(cmd: Sequence[str], dry_run: bool) -> None:
    text_cmd = " ".join(cmd)
    print(f"\n[RUN] {text_cmd}")
    if dry_run:
        return
    subprocess.run(cmd, cwd=str(REPO_ROOT), check=True)


def _load_calendar_dates(processed_dir: Path) -> List[str]:
    cal_path = processed_dir / "calendar.parquet"
    if not cal_path.exists():
        raise FileNotFoundError(f"Calendar file not found: {cal_path}")
    cal = pd.read_parquet(cal_path)
    if cal.empty:
        return []
    if "trade_date" in cal.columns:
        col = "trade_date"
    elif "date" in cal.columns:
        col = "date"
    else:
        col = str(cal.columns[0])
    dates = pd.to_datetime(cal[col], errors="coerce").dropna().dt.strftime("%Y-%m-%d").unique().tolist()
    return sorted(dates)


def _load_partition_dates(base_dir: Path) -> List[str]:
    if not base_dir.exists():
        return []
    pat = re.compile(r"^date=(\d{4}-\d{2}-\d{2})$")
    out: list[str] = []
    for p in base_dir.iterdir():
        if not p.is_dir():
            continue
        m = pat.match(p.name)
        if not m:
            continue
        if (p / "part-00000.parquet").exists():
            out.append(m.group(1))
    return sorted(out)


def _missing_dates(calendar_dates: Iterable[str], existing_dates: Iterable[str]) -> List[str]:
    return sorted(set(calendar_dates) - set(existing_dates))


def _maybe_add_flag(cmd: list[str], flag: str, enabled: bool) -> None:
    if enabled:
        cmd.append(flag)


def main() -> None:
    args = parse_args()

    if not args.skip_ingest_raw:
        _run([PYTHON, str(SCRIPT_DIR / "ingest_raw_to_mysql.py"), "--mode", "incremental"], dry_run=args.dry_run)

    if not args.skip_ingest_dividend:
        _run(
            [
                PYTHON,
                str(SCRIPT_DIR / "ingest_dividend_events_to_mysql.py"),
                "--mode",
                "incremental",
                "--year_type",
                "operate",
            ],
            dry_run=args.dry_run,
        )

    if not args.skip_adj_factor:
        _run(
            [PYTHON, str(SCRIPT_DIR / "build_adj_factor_daily.py"), "--mode", "incremental", "--adj_type", "backward"],
            dry_run=args.dry_run,
        )

    if not args.skip_export_processed:
        _run(
            [
                PYTHON,
                str(SCRIPT_DIR / "export_processed_from_mysql.py"),
                "--mode",
                "incremental",
                "--out_dir",
                args.processed_dir,
                "--workers",
                str(args.workers),
            ],
            dry_run=args.dry_run,
        )

    processed_dir = REPO_ROOT / args.processed_dir
    factors_dir = REPO_ROOT / args.factors_dir
    labels_dir = REPO_ROOT / args.labels_dir

    cal_dates = _load_calendar_dates(processed_dir)
    if not cal_dates:
        print("[WARN] Calendar is empty, skip factors/labels build.")
        return

    if not args.skip_factors:
        factor_missing = _missing_dates(cal_dates, _load_partition_dates(factors_dir))
        if factor_missing:
            factor_cmd = [
                PYTHON,
                str(SCRIPT_DIR / "build_factors.py"),
                "--start",
                factor_missing[0],
                "--end",
                factor_missing[-1],
                "--out-dir",
                args.factors_dir,
                "--workers",
                str(args.workers),
                "--chunk-size",
                str(args.chunk_size),
                "--checkpoint-enabled",
            ]
            if not args.no_resume:
                factor_cmd.append("--resume")
            if args.factors:
                factor_cmd.extend(["--factors", args.factors])
            _maybe_add_flag(factor_cmd, "--include-st", args.include_st)
            _maybe_add_flag(factor_cmd, "--allow-suspended", args.allow_suspended)
            _maybe_add_flag(factor_cmd, "--merge-existing", args.merge_existing_factors)
            _run(factor_cmd, dry_run=args.dry_run)
        else:
            print("\n[INFO] Factors are up to date with processed calendar.")

    if not args.skip_labels:
        label_missing = _missing_dates(cal_dates, _load_partition_dates(labels_dir))
        if label_missing:
            label_cmd = [
                PYTHON,
                str(SCRIPT_DIR / "build_labels.py"),
                "--start",
                label_missing[0],
                "--end",
                label_missing[-1],
                "--out-dir",
                args.labels_dir,
                "--workers",
                str(args.workers),
                "--chunk-size",
                str(args.chunk_size),
                "--checkpoint-enabled",
            ]
            if not args.no_resume:
                label_cmd.append("--resume")
            if args.label_horizons:
                label_cmd.extend(["--horizons", args.label_horizons])
            _maybe_add_flag(label_cmd, "--include-st", args.include_st)
            _maybe_add_flag(label_cmd, "--allow-suspended", args.allow_suspended)
            _run(label_cmd, dry_run=args.dry_run)
        else:
            print("\n[INFO] Labels are up to date with processed calendar.")

    print("\n[DONE] Daily update pipeline finished.")


if __name__ == "__main__":
    main()
