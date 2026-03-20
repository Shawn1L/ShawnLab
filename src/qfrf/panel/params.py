from __future__ import annotations

from typing import Any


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

