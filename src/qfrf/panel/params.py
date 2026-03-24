from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from qfrf.factors import list_factors


KEY_COLUMNS = {"trade_date", "ts_code"}
DEFAULT_N_QUANTILES = 10


def _parse_date(value: str) -> pd.Timestamp | None:
    ts = pd.to_datetime(str(value), errors="coerce")
    if pd.isna(ts):
        return None
    return pd.Timestamp(ts).normalize()


def _fmt_date(value: pd.Timestamp | None) -> str:
    if value is None:
        return ""
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _list_partition_dates(root: str | Path) -> list[str]:
    out: list[str] = []
    base = Path(root)
    if not base.exists():
        return out
    for child in base.iterdir():
        if not child.is_dir():
            continue
        name = str(child.name)
        if not name.startswith("date="):
            continue
        date_raw = name.split("=", 1)[1]
        ts = _parse_date(date_raw)
        if ts is None:
            continue
        if not (child / "part-00000.parquet").exists():
            continue
        out.append(_fmt_date(ts))
    return sorted(set(out))


def _partition_snapshot(root: str | Path) -> tuple[list[str], int]:
    dates = _list_partition_dates(root)
    latest_mtime_ns = 0
    base = Path(root)
    for trade_date in dates:
        path = base / f"date={trade_date}" / "part-00000.parquet"
        try:
            latest_mtime_ns = max(latest_mtime_ns, int(path.stat().st_mtime_ns))
        except Exception:
            continue
    return dates, latest_mtime_ns


@lru_cache(maxsize=16)
def _discover_columns_cached(root_str: str, partition_dates_key: tuple[str, ...], latest_mtime_ns: int) -> tuple[str, ...]:
    if not partition_dates_key:
        return ()
    names: set[str] = set()
    for trade_date in partition_dates_key:
        path = Path(root_str) / f"date={trade_date}" / "part-00000.parquet"
        if not path.exists():
            continue
        try:
            import pyarrow.parquet as pq

            schema_names = pq.ParquetFile(path).schema_arrow.names
        except Exception:
            try:
                schema_names = list(pd.read_parquet(path, columns=[]).columns)
            except Exception:
                continue
        for c in schema_names:
            c_str = str(c)
            if c_str and c_str not in KEY_COLUMNS:
                names.add(c_str)
    return tuple(sorted(names))


def _discover_columns(root: str | Path, partition_dates: list[str], latest_mtime_ns: int = 0) -> list[str]:
    return list(
        _discover_columns_cached(
            str(Path(root)),
            tuple(str(x) for x in partition_dates),
            int(latest_mtime_ns),
        )
    )


@lru_cache(maxsize=16)
def _build_task_param_context_base(
    factors_dir_str: str,
    labels_dir_str: str,
    factors_snapshot_mtime_ns: int,
    labels_snapshot_mtime_ns: int,
) -> dict[str, Any]:
    reasons: list[str] = []
    factor_dates, _ = _partition_snapshot(factors_dir_str)
    label_dates, _ = _partition_snapshot(labels_dir_str)
    factor_cols = _discover_columns(factors_dir_str, factor_dates, factors_snapshot_mtime_ns)
    label_cols = _discover_columns(labels_dir_str, label_dates, labels_snapshot_mtime_ns)

    try:
        registry_factors = sorted({str(x) for x in list_factors() if str(x)})
    except Exception:
        registry_factors = []

    if not factor_dates:
        reasons.append("未发现因子分区数据（data/factors/date=YYYY-MM-DD）。")
    if not label_dates:
        reasons.append("未发现标签分区数据（data/labels/date=YYYY-MM-DD）。")
    if not factor_cols:
        reasons.append("未发现可用因子列。")
    if not label_cols:
        reasons.append("未发现可用标签列。")
    if not registry_factors:
        reasons.append("因子注册表为空。")

    if registry_factors and factor_cols:
        inter = sorted(set(registry_factors) & set(factor_cols))
        available_factors = inter if inter else sorted(set(factor_cols))
        if not inter:
            reasons.append("因子注册表与分区数据无交集，已回退到分区因子列。")
    elif factor_cols:
        available_factors = sorted(set(factor_cols))
    else:
        available_factors = sorted(set(registry_factors))

    available_labels = sorted(set(label_cols))
    overlap_dates = sorted(set(factor_dates) & set(label_dates))

    if overlap_dates:
        available_start = _parse_date(overlap_dates[0])
        available_end = _parse_date(overlap_dates[-1])
    else:
        available_start = None
        available_end = None
        reasons.append("因子与标签分区无可用日期交集。")

    return {
        "available_factors": available_factors,
        "available_labels": available_labels,
        "available_start_date": _fmt_date(available_start),
        "available_end_date": _fmt_date(available_end),
        "empty_reasons": reasons,
    }


def build_task_param_context(
    *,
    factors_dir: str | Path = "data/factors",
    labels_dir: str | Path = "data/labels",
    preferred_start_date: str | None = None,
    preferred_end_date: str | None = None,
    default_n_quantiles: int = DEFAULT_N_QUANTILES,
) -> dict[str, Any]:
    factor_dates, factor_mtime_ns = _partition_snapshot(factors_dir)
    label_dates, label_mtime_ns = _partition_snapshot(labels_dir)
    base = _build_task_param_context_base(
        str(Path(factors_dir)),
        str(Path(labels_dir)),
        int(factor_mtime_ns),
        int(label_mtime_ns),
    )
    available_start = _parse_date(str(base.get("available_start_date", "")))
    available_end = _parse_date(str(base.get("available_end_date", "")))

    pref_start = _parse_date(str(preferred_start_date or ""))
    pref_end = _parse_date(str(preferred_end_date or ""))
    default_start = available_start
    default_end = available_end
    if default_start is not None and pref_start is not None:
        default_start = max(default_start, pref_start)
    if default_end is not None and pref_end is not None:
        default_end = min(default_end, pref_end)
    if default_start is not None and default_end is not None and default_start > default_end:
        default_start = available_start
        default_end = available_end

    return {
        "available_factors": list(base.get("available_factors", [])),
        "available_labels": list(base.get("available_labels", [])),
        "available_start_date": _fmt_date(available_start),
        "available_end_date": _fmt_date(available_end),
        "default_start_date": _fmt_date(default_start),
        "default_end_date": _fmt_date(default_end),
        "default_n_quantiles": max(2, int(default_n_quantiles)),
        "empty_reasons": list(base.get("empty_reasons", [])),
    }


def validate_task_params(
    context: dict[str, Any],
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
) -> list[str]:
    errors: list[str] = []
    factor = str(factor_name or "").strip()
    label = str(label_name or "").strip()
    available_factors = {str(x) for x in context.get("available_factors", []) if str(x)}
    available_labels = {str(x) for x in context.get("available_labels", []) if str(x)}
    available_start = _parse_date(str(context.get("available_start_date", "")))
    available_end = _parse_date(str(context.get("available_end_date", "")))

    if not factor:
        errors.append("因子不能为空。")
    elif not available_factors:
        errors.append("当前不可提交：可用因子资源为空。")
    elif factor not in available_factors:
        errors.append(f"非法因子: {factor}")

    if not label:
        errors.append("标签不能为空。")
    elif not available_labels:
        errors.append("当前不可提交：可用标签资源为空。")
    elif label not in available_labels:
        errors.append(f"非法标签: {label}")

    start_ts = _parse_date(start_date)
    end_ts = _parse_date(end_date)
    if start_ts is None or end_ts is None:
        errors.append("时间区间不能为空，且必须是合法日期。")
    elif start_ts > end_ts:
        errors.append("时间区间非法: start_date 不能晚于 end_date。")
    else:
        if available_start is None or available_end is None:
            errors.append("当前不可提交：缺少可用数据区间。")
        else:
            if start_ts < available_start or end_ts > available_end:
                errors.append(
                    "时间区间超出可用数据范围: "
                    f"{_fmt_date(available_start)} ~ {_fmt_date(available_end)}。"
                )

    nq = int(n_quantiles or 0)
    if nq < 2:
        errors.append("分组数非法: n_quantiles 必须 >= 2。")
    return errors


def available_param_options(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    factors = sorted({str(r.get("factor_name", "")) for r in rows if str(r.get("factor_name", ""))})
    labels = sorted({str(r.get("label_name", "")) for r in rows if str(r.get("label_name", ""))})
    quantiles = sorted(
        {
            int(r.get("n_quantiles", 0))
            for r in rows
            if str(r.get("n_quantiles", "")).strip() and int(r.get("n_quantiles", 0)) > 0
        }
    )
    starts = sorted({str(r.get("start_date", "")) for r in rows if str(r.get("start_date", ""))})
    ends = sorted({str(r.get("end_date", "")) for r in rows if str(r.get("end_date", ""))})
    pre_hashes = sorted({str(r.get("preprocessing_hash", "")) for r in rows if str(r.get("preprocessing_hash", ""))})
    return {
        "factor_name": factors,
        "label_name": labels,
        "n_quantiles": quantiles,
        "start_date": starts,
        "end_date": ends,
        "preprocessing_hash": pre_hashes,
    }


def find_matching_results(
    rows: list[dict[str, Any]],
    *,
    factor_name: str,
    label_name: str,
    n_quantiles: int,
    start_date: str,
    end_date: str,
    preprocessing_hash: str | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        if str(r.get("factor_name", "")) != str(factor_name):
            continue
        if str(r.get("label_name", "")) != str(label_name):
            continue
        if int(r.get("n_quantiles", 0) or 0) != int(n_quantiles):
            continue
        if str(r.get("start_date", "")) != str(start_date):
            continue
        if str(r.get("end_date", "")) != str(end_date):
            continue
        if preprocessing_hash and str(preprocessing_hash).strip() not in {"", "any"}:
            if str(r.get("preprocessing_hash", "")) != str(preprocessing_hash):
                continue
        out.append(r)
    out.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    return out


def build_missing_result_hint(
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
) -> str:
    return (
        "未找到匹配结果。可运行：\n"
        f"python scripts/evaluate_factor.py --start {start_date} --end {end_date} "
        f"--factor-name {factor_name} --label-name {label_name} --quantiles {int(n_quantiles)}"
    )
