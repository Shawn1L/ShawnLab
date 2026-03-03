from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))


def parse_args():
    parser = argparse.ArgumentParser(description="Generate markdown quality report for processed data.")
    parser.add_argument("--processed_dir", default="data/processed", help="Processed data directory")
    parser.add_argument("--out", default="artifacts/reports/data_quality.md", help="Markdown report output path")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for sampling")
    parser.add_argument("--sample_days", type=int, default=30, help="Number of daily partitions to sample")
    return parser.parse_args()


def _sample_dirs(dirs: list[Path], k: int, seed: int) -> list[Path]:
    if not dirs:
        return []
    rnd = random.Random(seed)
    if len(dirs) <= k:
        return dirs
    return rnd.sample(dirs, k)


def _read_daily_samples(daily_dirs: list[Path], max_rows_per_day: int, seed: int) -> pd.DataFrame:
    frames = []
    rnd = random.Random(seed)
    for d in daily_dirs:
        files = sorted(d.glob("*.parquet"))
        if not files:
            continue
        df = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)
        if len(df) > max_rows_per_day:
            df = df.sample(n=max_rows_per_day, random_state=rnd.randint(1, 10_000_000))
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def main():
    args = parse_args()
    processed_dir = Path(args.processed_dir)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    daily_root = processed_dir / "daily_by_date"
    universe_root = processed_dir / "universe"
    calendar_path = processed_dir / "calendar.parquet"
    reconcile_path = processed_dir / "reconcile.json"

    if not daily_root.exists() or not calendar_path.exists():
        raise FileNotFoundError("processed data not complete: missing daily_by_date or calendar.parquet")

    calendar_df = pd.read_parquet(calendar_path)
    calendar_df["date"] = pd.to_datetime(calendar_df["date"], errors="coerce")
    calendar_df = calendar_df.dropna().drop_duplicates().sort_values("date").reset_index(drop=True)

    daily_dirs = sorted([p for p in daily_root.glob("date=*") if p.is_dir()])
    sampled_daily_dirs = _sample_dirs(daily_dirs, args.sample_days, args.seed)
    sample_daily_df = _read_daily_samples(sampled_daily_dirs, max_rows_per_day=2500, seed=args.seed + 7)

    sample_rows = len(sample_daily_df)
    symbol_count = int(sample_daily_df["symbol"].astype(str).nunique()) if "symbol" in sample_daily_df.columns else 0

    duplicate_rows = 0
    duplicate_rate = 0.0
    if sample_rows > 0 and {"date", "symbol"}.issubset(sample_daily_df.columns):
        deduped = sample_daily_df.drop_duplicates(subset=["date", "symbol"], keep="last")
        duplicate_rows = sample_rows - len(deduped)
        duplicate_rate = duplicate_rows / sample_rows

    if duplicate_rows > 0:
        raise SystemExit(f"duplicate (date,symbol) found in sampled data: {duplicate_rows}/{sample_rows}")

    ohlc_bad = 0
    ohlc_ratio = 0.0
    if sample_rows > 0 and {"open", "high", "low", "close"}.issubset(sample_daily_df.columns):
        valid = (
            (sample_daily_df["high"] >= sample_daily_df["low"])
            & (sample_daily_df["open"] >= sample_daily_df["low"])
            & (sample_daily_df["open"] <= sample_daily_df["high"])
            & (sample_daily_df["close"] >= sample_daily_df["low"])
            & (sample_daily_df["close"] <= sample_daily_df["high"])
        )
        ohlc_bad = int((~valid).sum())
        ohlc_ratio = ohlc_bad / sample_rows

    vol_amt_bad = 0
    vol_amt_ratio = 0.0
    if sample_rows > 0 and {"volume", "amount"}.issubset(sample_daily_df.columns):
        valid = (sample_daily_df["volume"] >= 0) & (sample_daily_df["amount"] >= 0)
        vol_amt_bad = int((~valid).sum())
        vol_amt_ratio = vol_amt_bad / sample_rows

    uni_files = sorted(universe_root.glob("date=*.parquet")) if universe_root.exists() else []
    sampled_uni = _sample_dirs(uni_files, 20, args.seed + 99)
    uni_sizes = []
    for f in sampled_uni:
        df_u = pd.read_parquet(f)
        uni_sizes.append(int(df_u["symbol"].astype(str).nunique()) if "symbol" in df_u.columns else 0)
    uni_min = min(uni_sizes) if uni_sizes else 0
    uni_mean = float(sum(uni_sizes) / len(uni_sizes)) if uni_sizes else 0.0
    uni_max = max(uni_sizes) if uni_sizes else 0

    reconcile = {}
    if reconcile_path.exists():
        reconcile = json.loads(reconcile_path.read_text(encoding="utf-8"))
    stats = reconcile.get("stats", {})

    lines = [
        "# Data Quality Report",
        "",
        f"- processed_dir: `{processed_dir}`",
        f"- sampled_daily_partitions: {len(sampled_daily_dirs)} / total {len(daily_dirs)}",
        f"- sampled_rows: {sample_rows}",
        "",
        "## Calendar",
        f"- total_dates: {len(calendar_df)}",
        f"- date_range: {calendar_df['date'].min()} -> {calendar_df['date'].max()}",
        "",
        "## Sample Coverage",
        f"- sampled_symbol_count: {symbol_count}",
        f"- sampled_row_count: {sample_rows}",
        "",
        "## Primary Key Duplication (Sample)",
        f"- duplicate_rows: {duplicate_rows}",
        f"- duplicate_rate: {duplicate_rate:.6f}",
        "",
        "## OHLC Validity (Sample)",
        "- rules: `low<=open<=high`, `low<=close<=high`, `high>=low`",
        f"- bad_rows: {ohlc_bad}",
        f"- bad_ratio: {ohlc_ratio:.6f}",
        "",
        "## Volume/Amount Non-negative (Sample)",
        f"- bad_rows: {vol_amt_bad}",
        f"- bad_ratio: {vol_amt_ratio:.6f}",
        "",
        "## Universe (Sample 20 Days)",
        f"- sampled_days: {len(sampled_uni)}",
        f"- tradable_count_min: {uni_min}",
        f"- tradable_count_mean: {uni_mean:.2f}",
        f"- tradable_count_max: {uni_max}",
        "",
        "## Reconcile",
        f"- build_timestamp_utc: {reconcile.get('build_timestamp_utc', 'N/A')}",
        f"- input_rows: {stats.get('input_rows', 'N/A')}",
        f"- output_rows: {stats.get('output_rows', 'N/A')}",
        f"- dropped_bad_rows: {stats.get('dropped_bad_rows', 'N/A')}",
        f"- duplicated_rows: {stats.get('duplicated_rows', 'N/A')}",
    ]

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report written: {out_path}")


if __name__ == "__main__":
    main()

