from __future__ import annotations

import sys
from datetime import UTC, datetime
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

from qfrf.panel.artifact_index import (  # noqa: E402
    latest_factor_results,
    load_factor_result_index,
    versions_for_group,
)
from qfrf.panel.advanced import build_factor_correlation_matrix, build_nan_coverage_dataframe  # noqa: E402
from qfrf.panel.backtest import (  # noqa: E402
    build_backtest_option_label,
    build_backtest_table,
    build_equity_compare_wide,
)
from qfrf.panel.compare import (  # noqa: E402
    build_comparison_markdown,
    build_comparison_summary,
    build_metric_wide_dataframe,
    build_record_label,
    filter_compare_candidates,
)
from qfrf.panel.detail import (  # noqa: E402
    build_daily_ic_chart_df,
    build_detail_context,
    build_coverage_timeline_df,
    build_factor_distribution_hist_df,
    build_ic_histogram_df,
    build_quantile_returns_chart_df,
    build_rolling_ic_chart_df,
    build_spread_chart_df,
    load_detail_artifacts,
    missing_artifact_message,
)
from qfrf.panel.navigation import resolve_selected_result_id  # noqa: E402
from qfrf.panel.overview import (  # noqa: E402
    SORTABLE_METRICS,
    build_overview_chart_data,
    build_overview_dataframe,
    filter_and_sort_overview,
)
from qfrf.panel.presentation import (  # noqa: E402
    DEFAULT_FACTOR_SUMMARY_TOP_N,
    FACTOR_COLOR_SELECTION_MAX,
    build_factor_color_map,
    format_dataframe_for_display,
    format_metric_value,
    resolve_color_scope,
    sort_by_display_name,
    term_with_help,
)
from qfrf.panel.exporting import build_single_factor_export_bundle  # noqa: E402
from qfrf.panel.params import (  # noqa: E402
    available_param_options,
    build_task_param_context,
    find_matching_results,
    validate_task_params,
)
from qfrf.panel.ui_theme import inject_panel_theme  # noqa: E402
from qfrf.panel.pages.analysis_page import render_analysis_page  # noqa: E402
from qfrf.panel.pages.detail_page import render_detail_page  # noqa: E402
from qfrf.panel.pages.task_management_page import render_task_management_page  # noqa: E402
from qfrf.panel.session import (  # noqa: E402
    attach_params_snapshot_to_session,
    attach_result_to_session,
    attach_task_to_session,
    create_research_session,
    filter_rows_by_tags,
    load_factor_tags,
    load_research_sessions,
    upsert_factor_tags,
)
from qfrf.panel.state import OVERVIEW_QUERY_KEYS, build_overview_query_params, read_overview_state_from_query  # noqa: E402
from qfrf.panel.tasks import TaskCenter  # noqa: E402


_TASK_CENTERS: dict[str, TaskCenter] = {}
_TASK_CENTERS_SESSION_KEY = "_qfrf_task_centers"
_AUTO_REFRESH_TASK_TYPES = {"single_eval", "batch_eval", "coverage_report", "topk_backtest"}
_PAGE_ANALYSIS = "因子分析"
_PAGE_TASK_MANAGEMENT = "评估任务管理"
_LEGACY_PAGE_ALIASES = {
    "总览与详情": _PAGE_ANALYSIS,
    "多因子比较": _PAGE_ANALYSIS,
    "高级分析": _PAGE_ANALYSIS,
    "任务中心": _PAGE_TASK_MANAGEMENT,
}
_DEFAULT_PREPROCESSING: dict[str, object] = {
    "factor_nan_policy": "cross_section_median",
    "label_nan_policy": "drop",
    "winsorize_method": "mad",
    "standardize": True,
    "min_samples_per_day": 30,
}
_PREPROCESSING_REQUIRED_KEYS = {
    "factor_nan_policy",
    "label_nan_policy",
    "winsorize_method",
    "standardize",
    "min_samples_per_day",
}


def _coerce_bool_like(value: object, *, default: bool) -> bool:
    if isinstance(value, bool):
        return bool(value)
    if value is None:
        return bool(default)
    if isinstance(value, (int, float)):
        return bool(int(value))
    text = str(value).strip().lower()
    if text in {"true", "1", "yes", "y", "on"}:
        return True
    if text in {"false", "0", "no", "n", "off"}:
        return False
    return bool(default)


def _coerce_positive_int_like(value: object, *, default: int, min_value: int = 1) -> int:
    num = pd.to_numeric(value, errors="coerce")
    if pd.isna(num):
        return int(max(min_value, int(default)))
    try:
        out = int(num)
    except Exception:
        return int(max(min_value, int(default)))
    if out < int(min_value):
        return int(max(min_value, int(default)))
    return int(out)


def _normalize_preprocessing_snapshot(snapshot: dict[str, object] | None = None) -> dict[str, object]:
    raw = dict(snapshot or {})
    factor_nan_policy = str(raw.get("factor_nan_policy", _DEFAULT_PREPROCESSING["factor_nan_policy"]) or "cross_section_median")
    label_nan_policy = str(raw.get("label_nan_policy", _DEFAULT_PREPROCESSING["label_nan_policy"]) or "drop")
    winsorize_method_raw = raw.get("winsorize_method", _DEFAULT_PREPROCESSING["winsorize_method"])
    winsorize_method = "none" if winsorize_method_raw in {None, "", "none"} else str(winsorize_method_raw)
    standardize = _coerce_bool_like(raw.get("standardize", _DEFAULT_PREPROCESSING["standardize"]), default=True)
    min_samples_per_day = _coerce_positive_int_like(
        raw.get("min_samples_per_day", _DEFAULT_PREPROCESSING["min_samples_per_day"]),
        default=int(_DEFAULT_PREPROCESSING["min_samples_per_day"]),
        min_value=1,
    )
    return {
        "factor_nan_policy": factor_nan_policy,
        "label_nan_policy": label_nan_policy,
        "winsorize_method": winsorize_method,
        "standardize": standardize,
        "min_samples_per_day": int(min_samples_per_day),
    }


def _row_preprocessing_complete(row: dict[str, object]) -> bool:
    if "preprocessing_complete" in row:
        return bool(row.get("preprocessing_complete"))
    # Backward-compatible fallback for synthetic test payloads lacking this field.
    return True


def _resolve_preprocessing_snapshot_by_hash(
    rows: list[dict[str, object]],
    *,
    preprocessing_hash: str,
    fallback_snapshot: dict[str, object] | None = None,
) -> dict[str, object]:
    pre_hash = str(preprocessing_hash or "").strip()
    fallback = _normalize_preprocessing_snapshot(fallback_snapshot)
    if not pre_hash or pre_hash == "any":
        return fallback
    matched = [
        r
        for r in rows
        if isinstance(r, dict) and str(r.get("preprocessing_hash", "")).strip() == pre_hash
    ]
    if not matched:
        return fallback
    matched.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    top = matched[0]
    snapshot = top.get("preprocessing_snapshot")
    if isinstance(snapshot, dict):
        return _normalize_preprocessing_snapshot(snapshot)
    return fallback


def _resolve_preprocessing_snapshot_for_submit(
    rows: list[dict[str, object]],
    *,
    preprocessing_hash: str,
    fallback_snapshot: dict[str, object] | None = None,
) -> tuple[dict[str, object] | None, str | None]:
    pre_hash = str(preprocessing_hash or "").strip()
    fallback = _normalize_preprocessing_snapshot(fallback_snapshot)
    if not pre_hash or pre_hash == "any":
        return fallback, None
    matched = [
        r
        for r in rows
        if isinstance(r, dict) and str(r.get("preprocessing_hash", "")).strip() == pre_hash
    ]
    if not matched:
        return None, f"未找到预处理上下文: {pre_hash}"
    matched.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    top = matched[0]
    if not _row_preprocessing_complete(top):
        return None, f"预处理上下文缺失（legacy），无法无损复跑: {pre_hash}"
    snapshot = top.get("preprocessing_snapshot")
    if not isinstance(snapshot, dict) or not _PREPROCESSING_REQUIRED_KEYS.issubset(set(str(k) for k in snapshot.keys())):
        return None, f"预处理快照不完整，无法无损复跑: {pre_hash}"
    return _normalize_preprocessing_snapshot(snapshot), None


def _format_metric(v) -> str:
    return str(format_metric_value("auto", v))


def _render_colored_factor_bar(factor_bar: pd.DataFrame, *, y_title: str) -> None:
    if factor_bar.empty:
        st.info("无可用数据")
        return
    if hasattr(st, "altair_chart"):
        try:
            import altair as alt

            plot_df = factor_bar.copy()
            plot_df["__metric_value"] = pd.to_numeric(plot_df["score"], errors="coerce")
            chart = (
                alt.Chart(plot_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("factor_name:N", sort="-y", title="Factor"),
                    y=alt.Y("__metric_value:Q", title=str(y_title)),
                    color=alt.Color(
                        "factor_name:N",
                        scale=alt.Scale(
                            domain=plot_df["factor_name"].tolist(),
                            range=plot_df["factor_color"].tolist(),
                        ),
                        legend=None,
                    ),
                    tooltip=[
                        alt.Tooltip("factor_name:N", title="Factor"),
                        alt.Tooltip("__metric_value:Q", title=str(y_title)),
                    ],
                )
                .properties(height=280)
            )
            st.altair_chart(chart, use_container_width=True)
            return
        except Exception:
            pass
    if hasattr(st, "pyplot"):
        try:
            import matplotlib.pyplot as plt

            plot_df = factor_bar.copy()
            plot_df["score"] = pd.to_numeric(plot_df["score"], errors="coerce")
            fig = plt.figure(figsize=(9, 3.8), dpi=120)
            ax = fig.add_subplot(111)
            ax.bar(
                plot_df["factor_name"].astype(str).tolist(),
                plot_df["score"].tolist(),
                color=plot_df["factor_color"].astype(str).tolist() if "factor_color" in plot_df.columns else None,
            )
            ax.set_xlabel("Factor")
            ax.set_ylabel(str(y_title))
            for tick in ax.get_xticklabels():
                tick.set_rotation(45)
                tick.set_ha("right")
            fig.tight_layout()
            st.pyplot(fig)
            plt.close(fig)
            return
        except Exception:
            pass
    st.caption(f"Y轴: {y_title}")
    st.bar_chart(factor_bar.set_index("factor_name")["score"])


def _markdown_allow_html(body: str) -> None:
    try:
        st.markdown(body, unsafe_allow_html=True)
    except TypeError:
        # test doubles may not accept unsafe_allow_html
        st.markdown(body)


def _column_markdown_allow_html(col, body: str) -> None:
    try:
        col.markdown(body, unsafe_allow_html=True)
    except TypeError:
        col.markdown(body)


def _query_param_result_id() -> str | None:
    qp = st.query_params
    v = qp.get("result_id")
    if v is None:
        return None
    if isinstance(v, list):
        return str(v[0]) if v else None
    return str(v)


def _query_param_page() -> str | None:
    qp = st.query_params
    v = qp.get("page")
    if v is None:
        return None
    if isinstance(v, list):
        return str(v[0]) if v else None
    return str(v)


def _query_param_task_id() -> str | None:
    qp = st.query_params
    v = qp.get("task_id")
    if v is None:
        return None
    if isinstance(v, list):
        return str(v[0]) if v else None
    return str(v)


def _normalize_main_page(value: str | None) -> str:
    page = str(value or "").strip()
    if page in {_PAGE_ANALYSIS, _PAGE_TASK_MANAGEMENT}:
        return page
    return _LEGACY_PAGE_ALIASES.get(page, _PAGE_ANALYSIS)


def _query_page_matches_selected(query_value: str | None, selected_page: str) -> bool:
    return _normalize_main_page(query_value) == _normalize_main_page(selected_page)


def _render_main_workspace_nav(*, page_query_raw: str | None) -> str:
    page_options = [_PAGE_ANALYSIS, _PAGE_TASK_MANAGEMENT]
    default_page = _normalize_main_page(page_query_raw)
    default_index = page_options.index(default_page) if default_page in page_options else 0
    sidebar = getattr(st, "sidebar", None)
    selected = default_page
    if sidebar is not None and hasattr(sidebar, "radio"):
        selected = str(sidebar.radio("工作区", options=page_options, index=default_index))
    else:
        selected = str(st.selectbox("工作区", options=page_options, index=default_index))
    normalized = _normalize_main_page(selected)
    if not _query_page_matches_selected(page_query_raw, normalized):
        st.query_params["page"] = str(normalized)
    return normalized


def _redirect_to_task_center(task_id: str | object) -> None:
    tid = str(task_id or "").strip()
    if not tid:
        return
    st.query_params["page"] = _PAGE_TASK_MANAGEMENT
    st.query_params["task_id"] = tid


def _sync_overview_query_params(state: dict[str, object]) -> None:
    desired = build_overview_query_params(state)
    qp = st.query_params
    for k in OVERVIEW_QUERY_KEYS:
        if k in qp and k not in desired:
            del qp[k]
    for k, v in desired.items():
        if str(qp.get(k, "")) != str(v):
            qp[k] = str(v)


def _task_center_for_root(artifacts_root: str) -> TaskCenter:
    key = str(Path(str(artifacts_root)).resolve())
    centers = _TASK_CENTERS
    session_state = getattr(st, "session_state", None)
    if session_state is not None:
        maybe_centers = session_state.get(_TASK_CENTERS_SESSION_KEY)
        if isinstance(maybe_centers, dict):
            centers = maybe_centers
        else:
            session_state[_TASK_CENTERS_SESSION_KEY] = centers
    center = centers.get(key)
    if center is None:
        center = TaskCenter(store_dir=Path(key) / "panel" / "task_center", max_concurrent=2)
        centers[key] = center
        if session_state is not None:
            session_state[_TASK_CENTERS_SESSION_KEY] = centers
    return center


def _tick_task_center_and_maybe_refresh_index(
    center: TaskCenter,
    *,
    artifacts_root: str,
    refresh: bool = False,
    current_index: dict[str, object] | None = None,
) -> dict[str, object]:
    before_status = {
        str(r.get("task_id", "")): (
            str(r.get("status", "")),
            str(r.get("task_type", "")),
        )
        for r in center.list_tasks()
        if isinstance(r, dict) and str(r.get("task_id", ""))
    }
    center.tick()
    should_refresh = bool(refresh)
    if not should_refresh:
        for row in center.list_tasks():
            if not isinstance(row, dict):
                continue
            task_id = str(row.get("task_id", ""))
            if not task_id:
                continue
            prev = before_status.get(task_id)
            if prev is None:
                continue
            prev_status, task_type = prev
            now_status = str(row.get("status", ""))
            if prev_status == "running" and now_status == "success" and task_type in _AUTO_REFRESH_TASK_TYPES:
                should_refresh = True
                break
    if should_refresh or current_index is None:
        return load_factor_result_index(artifacts_root=artifacts_root, refresh=should_refresh)
    return current_index


def _stable_suffix(payload: dict[str, object]) -> str:
    raw = "|".join([f"{k}={payload[k]}" for k in sorted(payload.keys())])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


def _build_single_eval_task_plan(
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    artifacts_root: str,
    factor_nan_policy: str = "cross_section_median",
    label_nan_policy: str = "drop",
    winsorize_method: str = "mad",
    standardize: bool = True,
    min_samples_per_day: int = 30,
) -> dict[str, object]:
    pre = _normalize_preprocessing_snapshot(
        {
            "factor_nan_policy": factor_nan_policy,
            "label_nan_policy": label_nan_policy,
            "winsorize_method": winsorize_method,
            "standardize": standardize,
            "min_samples_per_day": min_samples_per_day,
        }
    )
    params = {
        "factor_name": str(factor_name),
        "label_name": str(label_name),
        "start_date": str(start_date),
        "end_date": str(end_date),
        "n_quantiles": int(n_quantiles),
        "factor_nan_policy": str(pre["factor_nan_policy"]),
        "label_nan_policy": str(pre["label_nan_policy"]),
        "winsorize_method": str(pre["winsorize_method"]),
        "standardize": bool(pre["standardize"]),
        "min_samples_per_day": int(pre["min_samples_per_day"]),
    }
    out_dir = (
        Path(str(artifacts_root))
        / "research"
        / str(factor_name)
        / str(label_name)
        / f"{start_date}_{end_date}_q{int(n_quantiles)}_{_stable_suffix(params)}"
    )
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "evaluate_factor.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--factor-name",
        str(factor_name),
        "--label-name",
        str(label_name),
        "--quantiles",
        str(int(n_quantiles)),
        "--factor-nan-policy",
        str(pre["factor_nan_policy"]),
        "--label-nan-policy",
        str(pre["label_nan_policy"]),
        "--winsorize-method",
        str(pre["winsorize_method"]),
        "--min-samples-per-day",
        str(int(pre["min_samples_per_day"])),
        "--out-dir",
        str(out_dir),
    ]
    if not bool(pre["standardize"]):
        command.append("--no-standardize")
    return {
        "task_type": "single_eval",
        "params": params,
        "command": command,
        "artifact_path": str((out_dir / "done.marker").resolve()),
        "script_path": str((REPO_ROOT / "scripts" / "evaluate_factor.py").resolve()),
        "out_dir": str(out_dir.resolve()),
    }


def _render_task_submit_preview(
    *,
    title: str,
    task_type: str,
    params: dict[str, object],
    script_path: str,
    out_dir: str,
) -> None:
    st.markdown(f"**{title}**")
    st.code(
        "\n".join(
            [
                f"task_type: {task_type}",
                f"script: {script_path}",
                f"out_dir: {out_dir}",
                f"params: {params}",
            ]
        )
    )


def _submit_single_eval_task(
    center: TaskCenter,
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    artifacts_root: str,
    factor_nan_policy: str = "cross_section_median",
    label_nan_policy: str = "drop",
    winsorize_method: str = "mad",
    standardize: bool = True,
    min_samples_per_day: int = 30,
    allow_reuse: bool = True,
) -> tuple[dict[str, object], str | None]:
    plan = _build_single_eval_task_plan(
        factor_name=str(factor_name),
        label_name=str(label_name),
        start_date=str(start_date),
        end_date=str(end_date),
        n_quantiles=int(n_quantiles),
        artifacts_root=str(artifacts_root),
        factor_nan_policy=str(factor_nan_policy),
        label_nan_policy=str(label_nan_policy),
        winsorize_method=str(winsorize_method),
        standardize=bool(standardize),
        min_samples_per_day=int(min_samples_per_day),
    )
    return center.submit_task(
        task_type=str(plan["task_type"]),
        params=dict(plan["params"]) if isinstance(plan["params"], dict) else {},
        command=[str(x) for x in plan["command"]] if isinstance(plan["command"], list) else [],
        artifact_path=str(plan["artifact_path"]),
        allow_reuse=bool(allow_reuse),
    )


def _notify_task_submission(
    *,
    center: TaskCenter,
    task: dict[str, object],
    reused: str | None,
    created_message: str,
    redirect_to_task_center: bool = True,
) -> None:
    if reused == "running":
        st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
    elif reused == "success":
        st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
    else:
        st.info(f"{created_message}: {task.get('task_id')}")
    center.tick()
    if redirect_to_task_center:
        _redirect_to_task_center(task.get("task_id"))


def _submit_single_eval_task_and_notify(
    center: TaskCenter,
    *,
    created_message: str = "已创建评估任务",
    redirect_to_task_center: bool = True,
    **kwargs,
) -> tuple[dict[str, object], str | None]:
    task, reused = _submit_single_eval_task(center, **kwargs)
    _notify_task_submission(
        center=center,
        task=task,
        reused=reused,
        created_message=created_message,
        redirect_to_task_center=redirect_to_task_center,
    )
    return task, reused


def _submit_batch_eval_task(
    center: TaskCenter,
    *,
    factor_names: list[str],
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    artifacts_root: str,
    min_samples_per_day: int = 30,
) -> tuple[dict[str, object], str | None]:
    params = {
        "factor_names": sorted([str(x) for x in factor_names]),
        "label_name": str(label_name),
        "start_date": str(start_date),
        "end_date": str(end_date),
        "n_quantiles": int(n_quantiles),
        "min_samples_per_day": int(min_samples_per_day),
    }
    suffix = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(str(artifacts_root)) / "research_batch" / f"{label_name}_{start_date}_{end_date}_{suffix}"
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "evaluate_factor_range.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--factor-names",
        ",".join(sorted([str(x) for x in factor_names])),
        "--label-name",
        str(label_name),
        "--quantiles",
        str(int(n_quantiles)),
        "--min-samples-per-day",
        str(int(min_samples_per_day)),
        "--out-dir",
        str(out_dir),
    ]
    return center.submit_task(
        task_type="batch_eval",
        params=params,
        command=command,
        artifact_path=str((out_dir / "factor_summary.csv").resolve()),
    )


def _submit_coverage_task(
    center: TaskCenter,
    *,
    start_date: str,
    end_date: str,
    artifacts_root: str,
) -> tuple[dict[str, object], str | None]:
    params = {
        "start_date": str(start_date),
        "end_date": str(end_date),
    }
    out_json = Path(str(artifacts_root)) / "reports" / f"factor_nan_coverage_report_{start_date}_{end_date}.json"
    out_csv = Path(str(artifacts_root)) / "reports" / f"factor_nan_coverage_report_{start_date}_{end_date}.csv"
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "audit" / "factor_nan_coverage_report.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--out-json",
        str(out_json),
        "--out-csv",
        str(out_csv),
    ]
    return center.submit_task(
        task_type="coverage_report",
        params=params,
        command=command,
        artifact_path=str(out_json.resolve()),
    )


def _submit_topk_backtest_task(
    center: TaskCenter,
    *,
    factor_name: str,
    label_name: str,
    start_date: str,
    end_date: str,
    n_quantiles: int,
    preprocessing_hash: str,
    artifacts_root: str,
    k: int = 20,
    rebalance_freq: str = "weekly",
    ascending: bool = False,
    initial_cash: float = 1_000_000.0,
    min_history: int = 60,
    commission_rate: float = 0.0003,
    stamp_tax_rate: float = 0.001,
    slippage_bps: float = 5.0,
    max_position_weight: float = 0.2,
) -> tuple[dict[str, object], str | None]:
    params = {
        "factor_name": str(factor_name),
        "label_name": str(label_name),
        "start_date": str(start_date),
        "end_date": str(end_date),
        "n_quantiles": int(n_quantiles),
        "preprocessing_hash": str(preprocessing_hash),
        "k": int(k),
        "rebalance_freq": str(rebalance_freq),
        "ascending": bool(ascending),
        "initial_cash": float(initial_cash),
        "min_history": int(min_history),
        "commission_rate": float(commission_rate),
        "stamp_tax_rate": float(stamp_tax_rate),
        "slippage_bps": float(slippage_bps),
        "max_position_weight": float(max_position_weight),
    }
    suffix = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_dir = (
        Path(str(artifacts_root))
        / "backtests"
        / str(factor_name)
        / f"{start_date}_{end_date}_k{int(k)}_{rebalance_freq}_{suffix}"
    )
    command = [
        sys.executable,
        str((REPO_ROOT / "scripts" / "run_factor_topk_backtest.py").resolve()),
        "--start",
        str(start_date),
        "--end",
        str(end_date),
        "--factor_name",
        str(factor_name),
        "--label_name",
        str(label_name),
        "--n_quantiles",
        str(int(n_quantiles)),
        "--preprocessing_hash",
        str(preprocessing_hash),
        "--k",
        str(int(k)),
        "--rebalance_freq",
        str(rebalance_freq),
        "--out_dir",
        str(out_dir),
        "--initial_cash",
        str(float(initial_cash)),
        "--min_history",
        str(int(min_history)),
        "--commission_rate",
        str(float(commission_rate)),
        "--stamp_tax_rate",
        str(float(stamp_tax_rate)),
        "--slippage_bps",
        str(float(slippage_bps)),
        "--max_position_weight",
        str(float(max_position_weight)),
    ]
    if bool(ascending):
        command.append("--ascending")
    return center.submit_task(
        task_type="topk_backtest",
        params=params,
        command=command,
        artifact_path=str((out_dir / "done.marker").resolve()),
    )


def _render_task_center(center: TaskCenter, *, selected_task_id: str | None = None) -> None:
    st.subheader("任务中心")
    ctl1, ctl2 = st.columns(2)
    max_c = int(ctl1.number_input("并发上限", min_value=1, max_value=8, value=int(center.max_concurrent), step=1))
    center.set_max_concurrent(max_c)
    if ctl2.button("刷新任务状态"):
        center.tick()
    rows = center.list_tasks()
    if not rows:
        st.info("暂无任务。")
        return
    table = pd.DataFrame(
        [
            {
                "task_id": r.get("task_id"),
                "status": r.get("status"),
                "type": r.get("task_type"),
                "created_at": r.get("created_at"),
                "started_at": r.get("started_at"),
                "ended_at": r.get("ended_at"),
                "retry_count": r.get("retry_count"),
                "dedup_hits": r.get("dedup_hits"),
                "artifact_path": r.get("artifact_path"),
                "error": r.get("error"),
            }
            for r in rows
        ]
    )
    st.dataframe(table, use_container_width=True, hide_index=True)
    options = [str(r.get("task_id", "")) for r in rows if str(r.get("task_id", ""))]
    if not options:
        return
    selected_id = str(selected_task_id or "")
    selected_index = options.index(selected_id) if selected_id in options else 0
    selected_task_id_now = st.selectbox("查看任务详情", options=options, index=selected_index)
    if str(st.query_params.get("task_id", "")) != str(selected_task_id_now):
        st.query_params["task_id"] = str(selected_task_id_now)
    task = center.get_task(selected_task_id_now)
    if not isinstance(task, dict):
        return
    detail_df = pd.DataFrame(
        [{"key": k, "value": str(v)} for k, v in task.items() if k not in {"params", "command"}]
        + [
            {"key": "params", "value": str(task.get("params", {}))},
            {"key": "command", "value": " ".join([str(x) for x in task.get("command", [])])},
        ]
    )
    st.dataframe(detail_df, use_container_width=True, hide_index=True)
    st.markdown("**最近日志**")
    st.code(center.read_task_log(selected_task_id_now, max_lines=120) or "(empty)")
    if st.button("重试该任务"):
        retried = center.retry_task(selected_task_id_now)
        if isinstance(retried, dict):
            st.info(f"已创建重试任务: {retried.get('task_id')}")
            center.tick()
        else:
            st.warning("重试失败：未找到任务。")


def _render_multi_factor_compare(index: dict[str, object], all_rows: list[dict[str, object]]) -> None:
    st.subheader("多因子比较")
    _markdown_allow_html(
        f"{term_with_help('比较说明', '因子')} / {term_with_help('分位分组', 'Quantile')} / "
        f"{term_with_help('预处理标识', 'Preprocessing Hash')}"
    )
    latest = latest_factor_results(index)
    if not latest:
        st.info("暂无可比较结果。")
        return
    latest_df = pd.DataFrame(latest)
    if latest_df.empty or "factor_name" not in latest_df.columns:
        st.info("暂无可比较结果。")
        return
    factor_options = sorted({str(x) for x in latest_df["factor_name"].dropna().astype(str).tolist()})
    if len(factor_options) < 2:
        st.warning("可比较因子少于 2 个。")
        return
    factor_best_ic_ir: dict[str, float] = {}
    for r in latest:
        if not isinstance(r, dict):
            continue
        factor = str(r.get("factor_name", ""))
        if not factor:
            continue
        metrics = r.get("summary_metrics", {})
        if not isinstance(metrics, dict):
            metrics = {}
        score = pd.to_numeric(metrics.get("ic_ir"), errors="coerce")
        if pd.isna(score):
            continue
        cur = factor_best_ic_ir.get(factor)
        if cur is None or float(score) > float(cur):
            factor_best_ic_ir[factor] = float(score)
    default_factors = [
        x[0]
        for x in sorted(factor_best_ic_ir.items(), key=lambda kv: kv[1], reverse=True)
        if str(x[0]) in set(factor_options)
    ][:4]
    if len(default_factors) < 2:
        default_factors = factor_options[: min(4, len(factor_options))]
    selected_factors = st.multiselect("比较因子（2-6）", options=factor_options, default=default_factors)
    selected_factors = [str(x) for x in selected_factors if str(x)]
    if len(selected_factors) < 2:
        st.warning("请至少选择 2 个因子。")
        return
    if len(selected_factors) > 6:
        st.warning("最多比较 6 个因子，已按前 6 个处理。")
        selected_factors = selected_factors[:6]
    compare_color_map = build_factor_color_map(selected_factors)
    if compare_color_map:
        legend = " ".join([f"{k}:{v}" for k, v in sorted(compare_color_map.items())])
        st.caption(f"比较颜色映射: {legend}")
    primary_factor = st.selectbox("主因子（高亮）", options=selected_factors, index=0)

    scope_rows = [r for r in all_rows if isinstance(r, dict) and str(r.get("factor_name", "")) in set(selected_factors)]
    label_options = sorted({str(r.get("label_name", "")) for r in scope_rows if str(r.get("label_name", ""))})
    quantile_options = sorted({int(r.get("n_quantiles", 0) or 0) for r in scope_rows if int(r.get("n_quantiles", 0) or 0) > 0})
    date_range_options = sorted({f"{r.get('start_date','')}~{r.get('end_date','')}" for r in scope_rows if str(r.get("start_date", ""))})
    preprocessing_options = sorted({str(r.get("preprocessing_hash", "")) for r in scope_rows if str(r.get("preprocessing_hash", ""))})
    f1, f2, f3, f4 = st.columns(4)
    filter_labels = f1.multiselect("标签过滤", options=label_options, default=[])
    filter_quantiles = f2.multiselect("分组数过滤", options=quantile_options, default=[])
    filter_dates = f3.multiselect("区间过滤", options=date_range_options, default=[])
    filter_pre = f4.multiselect("预处理Hash过滤", options=preprocessing_options, default=[])

    metric_col1, metric_col2 = st.columns(2)
    metric_key = metric_col1.selectbox(
        "比较指标",
        options=["rolling_mean_ic", "spread_return", "coverage_ratio"],
        index=0,
        format_func=lambda x: {
            "rolling_mean_ic": "Rolling IC",
            "spread_return": "Spread Return",
            "coverage_ratio": "Coverage Ratio",
        }[x],
    )
    axis_mode = metric_col2.selectbox("Y轴模式", options=["统一Y轴", "独立Y轴"], index=0)

    candidates = filter_compare_candidates(
        [r for r in all_rows if isinstance(r, dict)],
        factor_names=selected_factors,
        label_names=[str(x) for x in filter_labels],
        quantiles=[int(x) for x in filter_quantiles],
        date_ranges=[str(x) for x in filter_dates],
        preprocessing_hashes=[str(x) for x in filter_pre],
    )

    selected_records: list[dict[str, object]] = []
    st.markdown("**结果选择**")
    for factor in selected_factors:
        options = candidates.get(str(factor), [])
        if not options:
            st.warning(f"{factor}: 当前过滤条件下无可选结果。")
            continue
        label_map = {build_record_label(r): str(r.get("result_id", "")) for r in options if str(r.get("result_id", ""))}
        labels = list(label_map.keys())
        chosen_label = st.selectbox(f"{factor} 选择版本", options=labels, index=0)
        chosen_id = label_map.get(chosen_label, "")
        rec = next((r for r in options if str(r.get("result_id", "")) == str(chosen_id)), options[0])
        selected_records.append(rec)
    if len(selected_records) < 2:
        st.warning("有效比较结果不足 2 条，请调整筛选。")
        return

    summary_df = build_comparison_summary(selected_records)
    if "factor_name" in summary_df.columns:
        summary_df["is_primary"] = summary_df["factor_name"].astype(str) == str(primary_factor)
    st.dataframe(format_dataframe_for_display(summary_df), use_container_width=True, hide_index=True)

    artifacts_by_id: dict[str, dict[str, pd.DataFrame]] = {}
    for rec in selected_records:
        rid = str(rec.get("result_id", ""))
        artifacts_by_id[rid] = load_detail_artifacts(rec)
    wide = build_metric_wide_dataframe(selected_records, artifacts_by_id, metric_key=metric_key)
    st.markdown("**比较图表**")
    if wide.empty or len(wide.columns) <= 1:
        st.info("当前指标无可绘制数据。")
    else:
        if str(primary_factor) in set(wide.columns):
            wide = wide.rename(columns={str(primary_factor): f"★ {primary_factor}"})
        if axis_mode == "统一Y轴":
            st.line_chart(wide.set_index("trade_date"))
        else:
            series_cols = [c for c in wide.columns if c != "trade_date"]
            cols = st.columns(min(3, max(1, len(series_cols))))
            for idx, c in enumerate(series_cols):
                sub = wide[["trade_date", c]].dropna(subset=["trade_date"])
                if sub.empty:
                    continue
                is_primary_series = str(c) in {str(primary_factor), f"★ {primary_factor}"}
                title = f"★ {c}" if is_primary_series and not str(c).startswith("★ ") else str(c)
                cols[idx % len(cols)].markdown(f"**{title}**")
                cols[idx % len(cols)].line_chart(sub.set_index("trade_date"))

    st.markdown("**导出**")
    summary_csv = format_dataframe_for_display(summary_df).to_csv(index=False).encode("utf-8-sig")
    metric_csv = wide.to_csv(index=False).encode("utf-8-sig")
    report_md = build_comparison_markdown(records=selected_records, metric_key=metric_key, axis_mode=axis_mode).encode("utf-8")
    out1, out2, out3 = st.columns(3)
    out1.download_button("导出比较摘要CSV", data=summary_csv, file_name="multi_factor_compare_summary.csv", mime="text/csv")
    out2.download_button("导出序列CSV", data=metric_csv, file_name="multi_factor_compare_series.csv", mime="text/csv")
    out3.download_button("导出比较报告MD", data=report_md, file_name="multi_factor_compare_report.md", mime="text/markdown")


def _render_advanced_analysis(index: dict[str, object], all_rows: list[dict[str, object]]) -> None:
    st.subheader("高级分析")
    _markdown_allow_html(f"**{term_with_help('NaN Coverage 专区', 'NaN Coverage')}**")
    coverage_df = build_nan_coverage_dataframe(index)
    if coverage_df.empty:
        st.info("暂无 NaN coverage 报告。")
    else:
        st.dataframe(format_dataframe_for_display(coverage_df), use_container_width=True, hide_index=True)

    _markdown_allow_html(f"**{term_with_help('因子相关性矩阵（基于 Daily IC）', '因子相关性矩阵')}**")
    latest = [r for r in latest_factor_results(index) if isinstance(r, dict)]
    factor_options = sorted({str(r.get("factor_name", "")) for r in latest if str(r.get("factor_name", ""))})
    if len(factor_options) < 2:
        st.info("可用于相关性分析的因子不足 2 个。")
        return
    selected_factors = st.multiselect(
        "相关性因子（2-8）",
        options=factor_options,
        default=factor_options[: min(4, len(factor_options))],
    )
    selected_factors = [str(x) for x in selected_factors if str(x)]
    if len(selected_factors) < 2:
        st.info("请选择至少 2 个因子。")
        return
    selected_factors = selected_factors[:8]
    scoped_rows = [
        r for r in all_rows if isinstance(r, dict) and str(r.get("factor_name", "")) in set(selected_factors)
    ]
    if not scoped_rows:
        st.info("当前选择下暂无可用结果。")
        return

    ctx_col1, ctx_col2, ctx_col3, ctx_col4 = st.columns(4)
    label_options = sorted({str(r.get("label_name", "")) for r in scoped_rows if str(r.get("label_name", ""))})
    selected_label = ctx_col1.selectbox("相关性上下文: 标签", options=label_options, index=0) if label_options else ""
    label_scoped = [r for r in scoped_rows if str(r.get("label_name", "")) == str(selected_label)] if selected_label else scoped_rows

    date_options = sorted({f"{r.get('start_date','')}~{r.get('end_date','')}" for r in label_scoped if str(r.get("start_date", ""))})
    selected_date = ctx_col2.selectbox("相关性上下文: 区间", options=date_options, index=0) if date_options else ""
    date_scoped = [
        r for r in label_scoped if f"{r.get('start_date','')}~{r.get('end_date','')}" == str(selected_date)
    ] if selected_date else label_scoped

    quantile_options = sorted({
        int(r.get("n_quantiles", 0) or 0)
        for r in date_scoped
        if int(r.get("n_quantiles", 0) or 0) > 0
    })
    selected_quantile = (
        int(ctx_col3.selectbox("相关性上下文: 分组数", options=quantile_options, index=0)) if quantile_options else 0
    )
    quantile_scoped = [
        r for r in date_scoped if int(r.get("n_quantiles", 0) or 0) == int(selected_quantile)
    ] if selected_quantile > 0 else date_scoped

    pre_options = sorted({str(r.get("preprocessing_hash", "")) for r in quantile_scoped})
    selected_pre = ctx_col4.selectbox("相关性上下文: 预处理Hash", options=pre_options, index=0) if pre_options else ""
    aligned_rows = [r for r in quantile_scoped if str(r.get("preprocessing_hash", "")) == str(selected_pre)]

    by_factor: dict[str, dict[str, object]] = {}
    for r in aligned_rows:
        factor = str(r.get("factor_name", ""))
        cur = by_factor.get(factor)
        if cur is None or str(r.get("generated_at", "")) > str(cur.get("generated_at", "")):
            by_factor[factor] = r
    selected_records = [by_factor[f] for f in selected_factors if f in by_factor]
    if len(selected_records) < 2:
        st.warning("所选上下文下可比较因子不足 2 个，请调整上下文筛选。")
        return
    artifacts_by_id = {str(r.get("result_id", "")): load_detail_artifacts(r) for r in selected_records}
    corr = build_factor_correlation_matrix(records=selected_records, artifacts_by_id=artifacts_by_id)
    if corr.empty:
        st.info("相关性矩阵暂无可用数据。")
        return
    st.dataframe(corr, use_container_width=True)


def main() -> None:
    st.set_page_config(page_title="因子看板", layout="wide")
    st.title("因子看板")
    st.caption("V0.1")
    inject_panel_theme(st_module=st)

    artifacts_root = "artifacts"
    refresh = bool(st.session_state.pop("panel_refresh_index_requested", False))
    task_center = _task_center_for_root(artifacts_root)
    index = _tick_task_center_and_maybe_refresh_index(
        task_center,
        artifacts_root=artifacts_root,
        refresh=refresh,
    )

    stats = index.get("stats", {})
    st.caption(
        "发现结果: "
        f"factor_results={stats.get('factor_result_count', 0)}, "
        f"batch_summaries={stats.get('batch_summary_count', 0)}, "
        f"coverage_reports={stats.get('coverage_report_count', 0)}, "
        f"backtests={stats.get('backtest_count', 0)} | "
        f"index_generated_at={index.get('generated_at_utc', '')}"
    )
    page_query_raw = _query_param_page()
    page = _render_main_workspace_nav(page_query_raw=page_query_raw)
    page_api = SimpleNamespace(**globals())
    if page == _PAGE_TASK_MANAGEMENT:
        render_task_management_page(
            st_module=st,
            center=task_center,
            selected_task_id=_query_param_task_id(),
            api=page_api,
            artifacts_root=artifacts_root,
        )
        return

    render_analysis_page(
        st_module=st,
        index=index,
        task_center=task_center,
        artifacts_root=artifacts_root,
        api=page_api,
    )


if __name__ == "__main__":
    main()
