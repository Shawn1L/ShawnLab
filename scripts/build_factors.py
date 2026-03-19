from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.factors import (  # noqa: E402
    build_factors_for_date,
    build_validation_report,
    factor_specs,
    get_factors,
    get_required_history_start,
    list_factors,
    load_factor_panel,
    max_lookback,
    sample_manual_recalc_check,
)
from qfrf.data.api import get_calendar, get_universe, get_universe_by_dates  # noqa: E402
from qfrf.common.checkpoint import CheckpointStore  # noqa: E402
from qfrf.common.date_batch import execute_date_batch  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build factor parquet partitions by trade date.")
    parser.add_argument("--date", default=None, help="Single trade date (YYYY-MM-DD).")
    parser.add_argument("--start", default=None, help="Start date for range build (YYYY-MM-DD).")
    parser.add_argument("--end", default=None, help="End date for range build (YYYY-MM-DD).")
    parser.add_argument(
        "--factors",
        default=(
            "ret_1,ret_3,ret_5,ret_10,ret_20,ret_60,ret_120,"
            "volatility_5,volatility_10,volatility_20,volatility_60,"
            "volume_ratio_5_20,volume_mean_5,volume_mean_20,volume_std_20,volume_ratio_10_60,"
            "price_position_20,price_position_60,price_position_120,"
            "amplitude_5,amplitude_20"
        ),
        help="Comma-separated factor names.",
    )
    parser.add_argument("--out-dir", default="data/factors")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--merge-existing",
        action="store_true",
        help="If target partition exists, merge newly built factors into existing rows by (trade_date, ts_code).",
    )
    parser.add_argument(
        "--no-merge-existing",
        action="store_true",
        help="Disable merge mode explicitly.",
    )
    parser.add_argument(
        "--min-history",
        type=int,
        default=None,
        help="Minimum trading history rows for universe (default: auto by factor lookback).",
    )
    parser.add_argument("--include-st", action="store_true", help="Include ST stocks in universe.")
    parser.add_argument("--allow-suspended", action="store_true", help="Include suspended stocks.")
    parser.add_argument("--validate", action="store_true", help="Run and print basic quality report.")
    parser.add_argument(
        "--manual-check-sample",
        type=int,
        default=0,
        help="For single-date build, run sampled manual formula check with N symbols.",
    )
    parser.add_argument("--checkpoint-enabled", action="store_true", default=True, help="Enable checkpoint for range mode.")
    parser.add_argument("--no-checkpoint", action="store_true", help="Disable checkpoint for range mode.")
    parser.add_argument("--resume", action="store_true", default=True, help="Resume from checkpoint for range mode.")
    parser.add_argument("--no-resume", action="store_true", help="Disable resume from checkpoint for range mode.")
    parser.add_argument("--checkpoint-dir", default="artifacts/ingestion_checkpoints")
    parser.add_argument("--checkpoint-flush-every", type=int, default=50)
    parser.add_argument("--workers", type=int, default=2, help="Concurrent workers for range build.")
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1,
        help="Range mode only: build by date chunks to reuse one panel load (recommended: 20-40).",
    )
    parser.add_argument("--stop-on-error", action="store_true", help="Stop immediately if one date fails in range mode.")
    parser.add_argument("--list-factors", action="store_true", help="List available factor names and exit.")
    return parser.parse_args()


def _parse_factor_names(raw: str) -> list[str]:
    names = [s.strip() for s in str(raw).split(",") if s.strip()]
    if not names:
        raise ValueError("No factors selected.")
    return names


def _write_factor_catalog(out_dir: str, factor_names: list[str]) -> Path:
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "selected_factors": factor_names,
        "catalog": factor_specs(factor_names),
    }
    p = Path(out_dir) / "_meta" / "factor_catalog.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _print_progress(
    done: int,
    total: int,
    ok: int,
    failed: int,
    elapsed_seconds: float,
    *,
    avg_done: int | None = None,
    prefix: str = "Building factors",
) -> None:
    if total <= 0:
        return
    width = 30
    ratio = min(max(done / total, 0.0), 1.0)
    filled = int(width * ratio)
    bar = "#" * filled + "-" * (width - filled)
    base_done = int(done) if avg_done is None else int(avg_done)
    avg = (elapsed_seconds / base_done) if base_done > 0 else 0.0
    eta = avg * (total - done)
    msg = (
        f"\r{prefix} [{bar}] {done}/{total} ({ratio * 100:6.2f}%) "
        f"ok={ok} failed={failed} avg={avg:.3f}s/date eta={eta:.1f}s"
    )
    print(msg, end="", flush=True)
    if done >= total:
        print("")


def _signature_hash(signature: dict[str, object]) -> str:
    payload = json.dumps(signature, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:10]


def _checkpoint_signature(
    *,
    start: str,
    end: str,
    factor_names: list[str],
    out_dir: str,
    overwrite: bool,
    min_history: int,
    exclude_st: bool,
    require_trading: bool,
    merge_existing: bool,
) -> dict[str, object]:
    return {
        "task": "build_factors",
        "start": start,
        "end": end,
        "factor_names": sorted(set(factor_names)),
        "out_dir": str(out_dir),
        "overwrite": bool(overwrite),
        "min_history": int(min_history),
        "exclude_st": bool(exclude_st),
        "require_trading": bool(require_trading),
        "merge_existing": bool(merge_existing),
    }


def main() -> None:
    args = parse_args()
    if args.list_factors:
        print("\n".join(list_factors()))
        return

    factor_names = _parse_factor_names(args.factors)
    exclude_st = not bool(args.include_st)
    require_trading = not bool(args.allow_suspended)
    merge_existing = False if bool(args.no_merge_existing) else bool(args.merge_existing)
    checkpoint_enabled = False if bool(args.no_checkpoint) else bool(args.checkpoint_enabled)
    resume = False if bool(args.no_resume) else bool(args.resume)
    workers = max(1, int(args.workers))
    required_min_history = 1
    effective_min_history = (
        required_min_history
        if args.min_history is None
        else max(int(args.min_history), required_min_history)
    )

    if args.date:
        calendar = get_calendar(start="1990-01-01", end=args.date)
        df = build_factors_for_date(
            trade_date=args.date,
            factor_names=factor_names,
            out_dir=args.out_dir,
            overwrite=bool(args.overwrite),
            min_history=effective_min_history,
            exclude_st=exclude_st,
            require_trading=require_trading,
            mode="previous",
            merge_existing=merge_existing,
            calendar=calendar,
        )
        print(f"built date={pd.Timestamp(df['trade_date'].iloc[0]).strftime('%Y-%m-%d')} rows={len(df)}")
        if args.validate:
            report = build_validation_report(df=df, factor_columns=factor_names)
            print(json.dumps(report, ensure_ascii=False, indent=2))
        if int(args.manual_check_sample) > 0:
            resolved_date = pd.Timestamp(df["trade_date"].iloc[0]).strftime("%Y-%m-%d")
            hist_start = get_required_history_start(resolved_date, factor_names=factor_names)
            panel = load_factor_panel(
                symbols=df["ts_code"].tolist(),
                start=hist_start,
                end=resolved_date,
            )
            manual_report = sample_manual_recalc_check(
                panel_df=panel,
                factor_df=df,
                factor_columns=factor_names,
                trade_date=resolved_date,
                sample_size=int(args.manual_check_sample),
            )
            print(json.dumps({"manual_check": manual_report}, ensure_ascii=False, indent=2))
        catalog_path = _write_factor_catalog(args.out_dir, factor_names)
        print(f"catalog: {catalog_path}")
        return

    if not args.start or not args.end:
        raise ValueError("Either --date or both --start and --end must be provided.")

    start_bound = pd.to_datetime(args.start, errors="coerce")
    end_bound = pd.to_datetime(args.end, errors="coerce")
    if pd.isna(start_bound) or pd.isna(end_bound):
        raise ValueError(f"Invalid date range: start={args.start!r}, end={args.end!r}")
    if start_bound > end_bound:
        raise ValueError("start must be <= end.")

    calendar = get_calendar(start="1990-01-01", end=args.end)
    date_list = [
        pd.Timestamp(d).strftime("%Y-%m-%d")
        for d in calendar
        if start_bound <= pd.Timestamp(d) <= end_bound
    ]
    if not date_list:
        raise ValueError(f"No trading days found in range [{args.start}, {args.end}].")

    signature = _checkpoint_signature(
        start=args.start,
        end=args.end,
        factor_names=factor_names,
        out_dir=args.out_dir,
        overwrite=bool(args.overwrite),
        min_history=effective_min_history,
        exclude_st=exclude_st,
        require_trading=require_trading,
        merge_existing=merge_existing,
    )
    sig_hash = _signature_hash(signature)
    checkpoint_path = Path(args.checkpoint_dir) / f"factors_{args.end}_{sig_hash}.json"
    checkpoint = CheckpointStore(
        path=checkpoint_path,
        signature=signature,
        enabled=checkpoint_enabled,
        flush_every=int(args.checkpoint_flush_every),
    )

    done_set = checkpoint.done_set("daily") if (resume and checkpoint_enabled) else set()

    def _write_chunk(chunk_dates: list[str]) -> list[tuple[str, str, str | None]]:
        if not chunk_dates:
            return []

        date_universe: dict[str, list[str]] = {}
        union_symbols: set[str] = set()
        try:
            batch_uni = get_universe_by_dates(
                dates=chunk_dates,
                min_history=effective_min_history,
                exclude_st=exclude_st,
                require_trading=require_trading,
            )
        except Exception:
            batch_uni = {}
        for d in chunk_dates:
            syms = batch_uni.get(d) if batch_uni else None
            if syms is None:
                syms = get_universe(
                    date=d,
                    min_history=effective_min_history,
                    exclude_st=exclude_st,
                    require_trading=require_trading,
                    mode="error",
                )
            if not syms:
                return [("failed", d, f"Universe empty at {d}.")]
            date_universe[d] = syms
            union_symbols.update(syms)

        hist_start = get_required_history_start(chunk_dates[0], factor_names=factor_names, mode="error")
        panel = load_factor_panel(
            symbols=sorted(union_symbols),
            start=hist_start,
            end=chunk_dates[-1],
        )
        if panel.empty:
            return [("failed", d, f"Empty factor panel for chunk [{chunk_dates[0]}, {chunk_dates[-1]}].") for d in chunk_dates]

        factors = get_factors(factor_names)
        out = panel[["trade_date", "ts_code"]].copy()
        for factor in factors:
            out[factor.name] = factor.compute(panel)

        results: list[tuple[str, str, str | None]] = []
        for d in chunk_dates:
            try:
                partition_path = Path(args.out_dir) / f"date={d}" / "part-00000.parquet"
                if partition_path.exists() and not bool(args.overwrite):
                    results.append(("skipped", d, None))
                    continue
                dt = pd.Timestamp(d)
                cross = out[out["trade_date"] == dt].copy()
                cross = cross[cross["ts_code"].isin(set(date_universe[d]))]
                cross = cross.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
                if cross.empty:
                    results.append(("failed", d, f"No factor rows generated for {d}."))
                    continue
                partition_path.parent.mkdir(parents=True, exist_ok=True)
                cross.to_parquet(partition_path, index=False)
                results.append(("built", d, None))
            except Exception as exc:
                results.append(("failed", d, str(exc)))
        return results

    def _run_one(date_str: str) -> tuple[str, str | None]:
        try:
            partition_path = Path(args.out_dir) / f"date={date_str}" / "part-00000.parquet"
            if partition_path.exists() and not bool(args.overwrite) and not bool(merge_existing):
                return ("skipped", None)
            build_factors_for_date(
                trade_date=date_str,
                factor_names=factor_names,
                out_dir=args.out_dir,
                overwrite=bool(args.overwrite),
                min_history=effective_min_history,
                exclude_st=exclude_st,
                require_trading=require_trading,
                mode="error",
                merge_existing=merge_existing,
                calendar=calendar,
            )
            return ("built", None)
        except Exception as exc:
            return ("failed", str(exc))

    stats = execute_date_batch(
        date_list=date_list,
        done_set=done_set,
        checkpoint=checkpoint,
        run_one=_run_one,
        workers=workers,
        stop_on_error=bool(args.stop_on_error),
        progress_fn=lambda done, total, ok, failed, elapsed, avg_done, prefix: _print_progress(
            done=done,
            total=total,
            ok=ok,
            failed=failed,
            elapsed_seconds=elapsed,
            avg_done=avg_done,
            prefix=prefix,
        ),
        progress_prefix="Building factors (chunked)" if (int(args.chunk_size) > 1 and not bool(merge_existing)) else "Building factors",
        resume_prefix="Resuming factors",
        run_chunk=_write_chunk if (int(args.chunk_size) > 1 and not bool(merge_existing)) else None,
        chunk_size=int(args.chunk_size),
    )
    total = int(stats["total"])
    built = int(stats["built"])
    skipped = int(stats["skipped"])
    resumed = int(stats["resumed"])
    failed = int(stats["failed"])
    failed_dates = list(stats["failed_dates"])
    print(
        "build range done: "
        f"total_dates={total} built={built} skipped={skipped} resumed={resumed} failed={failed} "
        f"checkpoint={checkpoint_path}"
    )
    if failed_dates:
        show = failed_dates[:20]
        print(f"failed_dates(sample {len(show)}/{len(failed_dates)}): {','.join(show)}")

    catalog_path = _write_factor_catalog(args.out_dir, factor_names)
    print(f"catalog: {catalog_path}")


if __name__ == "__main__":
    main()
