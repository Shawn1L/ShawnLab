from __future__ import annotations

import sys
from datetime import UTC, datetime
import hashlib
from pathlib import Path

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


def _redirect_to_task_center(task_id: str | object) -> None:
    tid = str(task_id or "").strip()
    if not tid:
        return
    st.query_params["page"] = "任务中心"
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
    st.set_page_config(page_title="Factor Research Panel", layout="wide")
    st.title("Factor Research Panel (Phase 7)")

    artifacts_root = st.sidebar.text_input("Artifacts Root", value="artifacts")
    refresh = st.sidebar.button("Refresh Index")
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
    page_options = ["总览与详情", "多因子比较", "高级分析", "任务中心"]
    page_query = _query_param_page()
    page_default_index = page_options.index(page_query) if page_query in page_options else 0
    page = st.selectbox("页面", options=page_options, index=page_default_index)
    if str(st.query_params.get("page", "")) != str(page):
        st.query_params["page"] = str(page)
    if page == "多因子比较":
        rows = index.get("factor_results", [])
        if not isinstance(rows, list):
            rows = []
        _render_multi_factor_compare(index, [r for r in rows if isinstance(r, dict)])
        return
    if page == "高级分析":
        rows = index.get("factor_results", [])
        if not isinstance(rows, list):
            rows = []
        _render_advanced_analysis(index, [r for r in rows if isinstance(r, dict)])
        return
    if page == "任务中心":
        _render_task_center(task_center, selected_task_id=_query_param_task_id())
        return

    latest = latest_factor_results(index)
    all_rows = index.get("factor_results", [])
    if not isinstance(all_rows, list):
        all_rows = []
    base_df = build_overview_dataframe(latest)

    st.subheader("总览")
    _markdown_allow_html(
        f"{term_with_help('因子', '因子')} / {term_with_help('标签', '标签')} / "
        f"{term_with_help('分组数', '分组数')} / {term_with_help('Coverage', 'Coverage')}"
    )
    if base_df.empty:
        st.info("未发现可用 factor_result。")
        return

    query_state = read_overview_state_from_query(st.query_params)
    sort_by_default = query_state["sort_by"] if query_state["sort_by"] in SORTABLE_METRICS else "ic_ir"
    mode_options = ["gray", "hide", "only_low"]
    mode_default = query_state["low_coverage_mode"] if query_state["low_coverage_mode"] in mode_options else "gray"

    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)
    sort_by = filter_col1.selectbox("排序指标", options=SORTABLE_METRICS, index=SORTABLE_METRICS.index(sort_by_default))
    low_coverage_mode = filter_col2.selectbox(
        "低覆盖率处理",
        options=mode_options,
        format_func=lambda x: {"gray": "灰显", "hide": "过滤掉", "only_low": "仅低覆盖"}[x],
        index=mode_options.index(mode_default),
    )
    min_coverage = filter_col3.number_input(
        "Coverage阈值",
        min_value=0.0,
        max_value=1.0,
        value=float(query_state["min_coverage"]),
        step=0.05,
    )
    min_valid_days = int(
        filter_col4.number_input("最小有效天数", min_value=0, value=int(query_state["min_valid_days"]), step=1)
    )

    factor_options = sorted({str(x) for x in base_df["factor_name"].dropna().astype(str).tolist()})
    label_options = sorted({str(x) for x in base_df["label_name"].dropna().astype(str).tolist()})
    quantile_options = sorted({int(x) for x in pd.to_numeric(base_df["n_quantiles"], errors="coerce").dropna().astype(int).tolist()})
    min_start = pd.to_datetime(base_df["start_date"], errors="coerce").min()
    max_end = pd.to_datetime(base_df["end_date"], errors="coerce").max()

    filter_col5, filter_col6, filter_col7, filter_col8 = st.columns(4)
    factor_default = [x for x in query_state["factors"] if x in factor_options]
    label_default = [x for x in query_state["labels"] if x in label_options]
    quant_default = [x for x in query_state["quantiles"] if x in quantile_options]
    selected_factors = filter_col5.multiselect("因子", options=factor_options, default=factor_default)
    selected_labels = filter_col6.multiselect("标签", options=label_options, default=label_default)
    selected_quantiles = filter_col7.multiselect("分组数", options=quantile_options, default=quant_default)
    default_start = query_state.get("date_start")
    default_end = query_state.get("date_end")
    if default_start and default_end:
        start_ts = pd.to_datetime(default_start, errors="coerce")
        end_ts = pd.to_datetime(default_end, errors="coerce")
        if pd.notna(start_ts) and pd.notna(end_ts):
            date_default = (start_ts.date(), end_ts.date())
        else:
            date_default = (min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ()
    else:
        date_default = (min_start.date(), max_end.date()) if pd.notna(min_start) and pd.notna(max_end) else ()
    date_range = filter_col8.date_input(
        "时间区间",
        value=date_default,
    )
    date_start = None
    date_end = None
    if isinstance(date_range, tuple) and len(date_range) == 2:
        date_start = str(date_range[0])
        date_end = str(date_range[1])

    _sync_overview_query_params(
        {
            "sort_by": sort_by,
            "low_coverage_mode": low_coverage_mode,
            "min_coverage": float(min_coverage),
            "min_valid_days": int(min_valid_days),
            "factors": selected_factors,
            "labels": selected_labels,
            "quantiles": selected_quantiles,
            "date_start": date_start,
            "date_end": date_end,
        }
    )

    tag_store_dir = Path(str(artifacts_root)) / "panel"
    factor_tags_map = load_factor_tags(store_dir=tag_store_dir)
    all_known_tags = sorted({t for tags in factor_tags_map.values() for t in tags})
    tag_col = st.columns(1)[0]
    selected_required_tags = tag_col.multiselect("因子标签筛选", options=all_known_tags, default=[])

    table = filter_and_sort_overview(
        base_df,
        sort_by=sort_by,
        factor_names=selected_factors,
        label_names=selected_labels,
        quantiles=selected_quantiles,
        date_start=date_start,
        date_end=date_end,
        min_coverage=float(min_coverage),
        min_valid_days=min_valid_days,
        low_coverage_mode=low_coverage_mode,
    )
    if selected_required_tags:
        filtered_rows = filter_rows_by_tags(
            [r for r in latest if isinstance(r, dict)],
            required_tags=[str(x) for x in selected_required_tags],
            tags_map=factor_tags_map,
        )
        filtered_ids = {str(r.get("result_id", "")) for r in filtered_rows}
        table = table[table["result_id"].astype(str).isin(filtered_ids)].reset_index(drop=True)
    displayed_factors = sorted({str(x) for x in table["factor_name"].dropna().astype(str).tolist()}) if not table.empty else []
    _color_scope, color_warn = resolve_color_scope(
        selected_factors=[str(x) for x in selected_factors],
        displayed_factors=displayed_factors,
        max_size=int(FACTOR_COLOR_SELECTION_MAX),
    )
    if color_warn:
        st.warning(color_warn)
    st.markdown("**任务快捷入口**")
    quick_col1, quick_col2 = st.columns(2)
    batch_start = date_start or str(base_df["start_date"].dropna().astype(str).min())
    batch_end = date_end or str(base_df["end_date"].dropna().astype(str).max())
    batch_factors = sorted({str(x) for x in table["factor_name"].dropna().astype(str).tolist()}) if not table.empty else []
    batch_labels = sorted({str(x) for x in table["label_name"].dropna().astype(str).tolist()}) if not table.empty else []
    batch_quantiles = (
        sorted({int(x) for x in pd.to_numeric(table["n_quantiles"], errors="coerce").dropna().astype(int).tolist()})
        if not table.empty
        else []
    )
    if quick_col1.button("发起批量评估任务（当前筛选）"):
        if table.empty or not batch_factors:
            st.warning("当前筛选下无可用因子，无法创建批量评估任务。")
        elif len(batch_labels) != 1:
            st.warning(f"当前筛选包含 {len(batch_labels)} 个标签，请先筛选到单一标签后再发起批量任务。")
        elif len(batch_quantiles) != 1:
            st.warning(f"当前筛选包含 {len(batch_quantiles)} 个分组数，请先筛选到单一分组数后再发起批量任务。")
        else:
            task, reused = _submit_batch_eval_task(
                task_center,
                factor_names=batch_factors,
                label_name=batch_labels[0],
                start_date=str(batch_start),
                end_date=str(batch_end),
                n_quantiles=int(batch_quantiles[0]),
                artifacts_root=artifacts_root,
            )
            if reused == "running":
                st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
            elif reused == "success":
                st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
            else:
                st.info(f"已创建批量评估任务: {task.get('task_id')}")
            task_center.tick()
    if quick_col2.button("发起 Coverage 任务（当前区间）"):
        if not batch_start or not batch_end:
            st.warning("当前区间无效，无法创建 coverage 任务。")
        else:
            task, reused = _submit_coverage_task(
                task_center,
                start_date=str(batch_start),
                end_date=str(batch_end),
                artifacts_root=artifacts_root,
            )
            if reused == "running":
                st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
            elif reused == "success":
                st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
            else:
                st.info(f"已创建 coverage 任务: {task.get('task_id')}")
            task_center.tick()

    st.markdown("**新建单因子评估任务**")
    new_task_context = build_task_param_context(
        preferred_start_date=str(batch_start or ""),
        preferred_end_date=str(batch_end or ""),
    )
    new_task_factors = [str(x) for x in new_task_context.get("available_factors", []) if str(x)]
    new_task_labels = [str(x) for x in new_task_context.get("available_labels", []) if str(x)]
    if not new_task_factors:
        new_task_factors = ["<资源不可用>"]
    if not new_task_labels:
        new_task_labels = ["<资源不可用>"]
    new_default_nq = int(new_task_context.get("default_n_quantiles", 10) or 10)
    new_default_start = pd.to_datetime(str(new_task_context.get("default_start_date", "")), errors="coerce")
    new_default_end = pd.to_datetime(str(new_task_context.get("default_end_date", "")), errors="coerce")
    create_pre_hash_options = sorted(
        {
            str(r.get("preprocessing_hash", ""))
            for r in all_rows
            if isinstance(r, dict) and str(r.get("preprocessing_hash", ""))
        }
    )
    if create_pre_hash_options:
        create_pre_hash_options = ["any"] + create_pre_hash_options
    else:
        create_pre_hash_options = ["any"]
    create_cols = st.columns(5)
    create_factor = create_cols[0].selectbox("新建任务: 因子", options=new_task_factors, index=0)
    create_label = create_cols[1].selectbox("新建任务: 标签", options=new_task_labels, index=0)
    create_nq = int(create_cols[2].number_input("新建任务: 分组数", min_value=2, value=max(2, new_default_nq), step=1))
    create_pre_hash = create_cols[3].selectbox("新建任务: 预处理Hash", options=create_pre_hash_options, index=0)
    create_date_range = create_cols[4].date_input(
        "新建任务: 时间区间",
        value=(
            new_default_start.date() if pd.notna(new_default_start) else pd.Timestamp("2025-01-01").date(),
            new_default_end.date() if pd.notna(new_default_end) else pd.Timestamp("2025-12-31").date(),
        ),
    )
    create_start = (
        str(create_date_range[0]) if isinstance(create_date_range, tuple) and len(create_date_range) == 2 else str(batch_start or "")
    )
    create_end = (
        str(create_date_range[1]) if isinstance(create_date_range, tuple) and len(create_date_range) == 2 else str(batch_end or "")
    )
    base_rows = [r for r in all_rows if isinstance(r, dict)]
    create_pre_snapshot, create_pre_error = _resolve_preprocessing_snapshot_for_submit(
        base_rows,
        preprocessing_hash=str(create_pre_hash),
    )
    if not isinstance(create_pre_snapshot, dict):
        create_pre_snapshot = _normalize_preprocessing_snapshot({})
    create_errors = validate_task_params(
        new_task_context,
        factor_name=str(create_factor),
        label_name=str(create_label),
        start_date=str(create_start),
        end_date=str(create_end),
        n_quantiles=int(create_nq),
    )
    if create_pre_error:
        create_errors = list(create_errors) + [str(create_pre_error)]
    create_plan = _build_single_eval_task_plan(
        factor_name=str(create_factor),
        label_name=str(create_label),
        start_date=str(create_start),
        end_date=str(create_end),
        n_quantiles=int(create_nq),
        artifacts_root=artifacts_root,
        factor_nan_policy=str(create_pre_snapshot["factor_nan_policy"]),
        label_nan_policy=str(create_pre_snapshot["label_nan_policy"]),
        winsorize_method=str(create_pre_snapshot["winsorize_method"]),
        standardize=bool(create_pre_snapshot["standardize"]),
        min_samples_per_day=int(create_pre_snapshot["min_samples_per_day"]),
    )
    _render_task_submit_preview(
        title="提交前确认（新建单因子任务）",
        task_type=str(create_plan["task_type"]),
        params=dict(create_plan["params"]) if isinstance(create_plan["params"], dict) else {},
        script_path=str(create_plan["script_path"]),
        out_dir=str(create_plan["out_dir"]),
    )
    if create_errors:
        st.warning("新建任务参数校验失败。")
        st.code("\n".join([f"- {x}" for x in create_errors]))
    matched_create: list[dict[str, object]] = []
    if str(create_pre_hash) != "any":
        matched_create = find_matching_results(
            base_rows,
            factor_name=str(create_factor),
            label_name=str(create_label),
            n_quantiles=int(create_nq),
            start_date=str(create_start),
            end_date=str(create_end),
            preprocessing_hash=str(create_pre_hash),
        )
    if matched_create:
        latest_match = matched_create[0]
        st.info(f"命中已有成功结果: {latest_match.get('result_id')}")
        if st.button("查看命中结果（新建入口）"):
            st.query_params["result_id"] = str(latest_match.get("result_id", ""))
        if st.button("重新运行该参数（新建入口）"):
            if not _row_preprocessing_complete(latest_match):
                st.warning("命中结果为 legacy 预处理上下文，无法无损复跑。请先选择非 legacy 结果。")
            else:
                latest_snapshot_raw = latest_match.get("preprocessing_snapshot")
                latest_snapshot = _normalize_preprocessing_snapshot(
                    dict(latest_snapshot_raw) if isinstance(latest_snapshot_raw, dict) and latest_snapshot_raw else create_pre_snapshot
                )
                _submit_single_eval_task_and_notify(
                    task_center,
                    factor_name=str(create_factor),
                    label_name=str(create_label),
                    start_date=str(create_start),
                    end_date=str(create_end),
                    n_quantiles=int(create_nq),
                    artifacts_root=artifacts_root,
                    factor_nan_policy=str(latest_snapshot["factor_nan_policy"]),
                    label_nan_policy=str(latest_snapshot["label_nan_policy"]),
                    winsorize_method=str(latest_snapshot["winsorize_method"]),
                    standardize=bool(latest_snapshot["standardize"]),
                    min_samples_per_day=int(latest_snapshot["min_samples_per_day"]),
                    allow_reuse=False,
                    created_message="已创建重新运行任务",
                )
    else:
        if st.button("提交新建单因子任务"):
            if create_errors:
                st.warning("新建任务参数校验失败。")
            else:
                _submit_single_eval_task_and_notify(
                    task_center,
                    factor_name=str(create_factor),
                    label_name=str(create_label),
                    start_date=str(create_start),
                    end_date=str(create_end),
                    n_quantiles=int(create_nq),
                    artifacts_root=artifacts_root,
                    factor_nan_policy=str(create_pre_snapshot["factor_nan_policy"]),
                    label_nan_policy=str(create_pre_snapshot["label_nan_policy"]),
                    winsorize_method=str(create_pre_snapshot["winsorize_method"]),
                    standardize=bool(create_pre_snapshot["standardize"]),
                    min_samples_per_day=int(create_pre_snapshot["min_samples_per_day"]),
                )

    def _gray_low_coverage(row: pd.Series) -> list[str]:
        if bool(row.get("low_coverage", False)) and low_coverage_mode == "gray":
            return ["background-color: #f2f2f2; color: #666666"] * len(row)
        return [""] * len(row)

    export_df = table.drop(columns=["start_ts", "end_ts"], errors="ignore")
    csv_bytes = export_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "导出当前结果 CSV",
        data=csv_bytes,
        file_name="factor_overview_filtered.csv",
        mime="text/csv",
    )

    if table.empty:
        st.warning("当前筛选条件下无结果。")
        return

    y_title = sort_by_display_name(str(sort_by))
    _markdown_allow_html(
        f"**Top 因子摘要（Top {int(DEFAULT_FACTOR_SUMMARY_TOP_N)}）** "
        f"<span style='color:#666;'>Y轴: {y_title}</span>"
    )
    factor_bar = build_overview_chart_data(table, sort_by=sort_by, top_n=int(DEFAULT_FACTOR_SUMMARY_TOP_N))
    bar_factors = [str(x) for x in factor_bar.get("factor_name", pd.Series(dtype=str)).astype(str).tolist()]
    factor_color_map = build_factor_color_map(bar_factors)
    if factor_color_map:
        legend_items = "".join(
            [
                f"<span style='display:inline-block;margin-right:12px;'>"
                f"<span style='display:inline-block;width:10px;height:10px;background:{c};border-radius:50%;margin-right:4px;'></span>{f}"
                f"</span>"
                for f, c in sorted(factor_color_map.items())
            ]
        )
        _markdown_allow_html(f"**因子颜色映射**: {legend_items}")
    _render_colored_factor_bar(factor_bar, y_title=y_title)

    display_df = format_dataframe_for_display(export_df.copy())
    st.dataframe(display_df.style.apply(_gray_low_coverage, axis=1), use_container_width=True, hide_index=True)
    st.subheader("详情入口")

    visible_ids = display_df["result_id"].astype(str).tolist()
    all_rows_dict = {
        str(r.get("result_id", "")): r
        for r in all_rows
        if isinstance(r, dict) and str(r.get("result_id", ""))
    }
    visible_rows_ordered = [all_rows_dict[rid] for rid in visible_ids if rid in all_rows_dict]
    visible_group_keys = {str(r.get("group_key", "")) for r in visible_rows_ordered}
    allowed_rows_ordered = list(visible_rows_ordered)
    allowed_ids = {str(r.get("result_id", "")) for r in allowed_rows_ordered}
    for r in all_rows:
        if not isinstance(r, dict):
            continue
        if str(r.get("group_key", "")) not in visible_group_keys:
            continue
        rid = str(r.get("result_id", ""))
        if not rid or rid in allowed_ids:
            continue
        allowed_rows_ordered.append(r)
        allowed_ids.add(rid)
    allowed_rows_dict = {
        str(r.get("result_id", "")): r
        for r in allowed_rows_ordered
        if str(r.get("result_id", ""))
    }

    query_result_id = _query_param_result_id()
    selected_seed, options = resolve_selected_result_id(
        query_result_id=query_result_id,
        latest_rows=visible_rows_ordered,
        all_rows=allowed_rows_ordered,
    )
    if not options:
        st.info("未发现可选结果。")
        return
    selected_index = options.index(selected_seed) if (selected_seed in options) else 0
    selected_result_id = st.selectbox("选择结果进入详情", options=options, index=selected_index)
    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
        st.query_params["result_id"] = str(selected_result_id)

    selected = allowed_rows_dict.get(str(selected_result_id))
    if not isinstance(selected, dict):
        st.warning("未找到选中的结果。")
        return

    st.subheader("单结果详情")
    st.markdown("**参数切换（优先读取已有结果）**")
    param_scope_rows = [r for r in allowed_rows_ordered if isinstance(r, dict)]
    param_options = available_param_options(param_scope_rows)
    task_param_context = build_task_param_context(
        preferred_start_date=str(selected.get("start_date", "")),
        preferred_end_date=str(selected.get("end_date", "")),
    )
    default_factor = str(selected.get("factor_name", ""))
    default_label = str(selected.get("label_name", ""))
    default_nq = int(selected.get("n_quantiles", 0) or 0)
    default_pre_hash = str(selected.get("preprocessing_hash", ""))
    selected_min_samples_per_day = (
        _coerce_positive_int_like(
            selected.get("summary_metrics", {}).get("min_samples_per_day", 30),
            default=30,
            min_value=1,
        )
        if isinstance(selected.get("summary_metrics", {}), dict)
        else 30
    )
    selected_pre_snapshot = _normalize_preprocessing_snapshot(
        dict(selected.get("preprocessing_snapshot", {})) if isinstance(selected.get("preprocessing_snapshot", {}), dict) else {}
    )
    selected_pre_snapshot["min_samples_per_day"] = int(selected_min_samples_per_day)
    task_factor_options = [str(x) for x in task_param_context.get("available_factors", []) if str(x)]
    task_label_options = [str(x) for x in task_param_context.get("available_labels", []) if str(x)]
    task_context_reasons = [str(x) for x in task_param_context.get("empty_reasons", []) if str(x)]
    if task_context_reasons:
        st.info("任务参数资源诊断:\n" + "\n".join([f"- {x}" for x in task_context_reasons[:4]]))
    if not task_factor_options:
        task_factor_options = ["<资源不可用>"]
    if not task_label_options:
        task_label_options = ["<资源不可用>"]
    quantile_options = sorted(
        {
            int(x)
            for x in [task_param_context.get("default_n_quantiles", 10), default_nq]
            + [int(v) for v in param_options.get("n_quantiles", [])]
            if int(x or 0) >= 2
        }
    )
    if not quantile_options:
        quantile_options = [10]
    param_cols = st.columns(5)
    chosen_factor = param_cols[0].selectbox(
        "参数: 因子",
        options=task_factor_options,
        index=(task_factor_options.index(default_factor) if default_factor in task_factor_options else 0),
    )
    chosen_label = param_cols[1].selectbox(
        "参数: 标签",
        options=task_label_options,
        index=(task_label_options.index(default_label) if default_label in task_label_options else 0),
    )
    chosen_nq = int(param_cols[2].number_input("参数: 分组数", min_value=2, value=int(default_nq or quantile_options[0]), step=1))
    pre_hash_options = ["any"] + [h for h in param_options["preprocessing_hash"] if h]
    chosen_pre_hash = param_cols[3].selectbox(
        "参数: 预处理Hash",
        options=pre_hash_options,
        index=(pre_hash_options.index(default_pre_hash) if default_pre_hash in pre_hash_options else 0),
    )
    context_start = pd.to_datetime(str(task_param_context.get("default_start_date", "")), errors="coerce")
    context_end = pd.to_datetime(str(task_param_context.get("default_end_date", "")), errors="coerce")
    current_start = pd.to_datetime(str(selected.get("start_date", "")), errors="coerce")
    current_end = pd.to_datetime(str(selected.get("end_date", "")), errors="coerce")
    chosen_date_range = param_cols[4].date_input(
        "参数: 时间区间",
        value=(
            current_start.date()
            if pd.notna(current_start)
            else (context_start.date() if pd.notna(context_start) else pd.Timestamp("2025-01-01").date()),
            current_end.date()
            if pd.notna(current_end)
            else (context_end.date() if pd.notna(context_end) else pd.Timestamp("2025-12-31").date()),
        ),
    )
    chosen_start = str(chosen_date_range[0]) if isinstance(chosen_date_range, tuple) and len(chosen_date_range) == 2 else str(selected.get("start_date", ""))
    chosen_end = str(chosen_date_range[1]) if isinstance(chosen_date_range, tuple) and len(chosen_date_range) == 2 else str(selected.get("end_date", ""))
    default_pre_hash_choice = default_pre_hash if default_pre_hash else "any"
    params_changed = any(
        [
            str(chosen_factor) != str(default_factor),
            str(chosen_label) != str(default_label),
            int(chosen_nq) != int(default_nq),
            str(chosen_pre_hash) != str(default_pre_hash_choice),
            str(chosen_start) != str(selected.get("start_date", "")),
            str(chosen_end) != str(selected.get("end_date", "")),
        ]
    )
    chosen_pre_snapshot, chosen_pre_error = _resolve_preprocessing_snapshot_for_submit(
        param_scope_rows,
        preprocessing_hash=str(chosen_pre_hash),
        fallback_snapshot=selected_pre_snapshot,
    )
    if not isinstance(chosen_pre_snapshot, dict):
        chosen_pre_snapshot = _normalize_preprocessing_snapshot(selected_pre_snapshot)
    if params_changed:
        validate_errors = validate_task_params(
            task_param_context,
            factor_name=str(chosen_factor),
            label_name=str(chosen_label),
            start_date=str(chosen_start),
            end_date=str(chosen_end),
            n_quantiles=int(chosen_nq),
        )
        if chosen_pre_error:
            validate_errors = list(validate_errors) + [str(chosen_pre_error)]
        if validate_errors:
            st.warning("任务参数校验失败，无法提交。")
            st.code("\n".join([f"- {x}" for x in validate_errors]))
        else:
            changed_plan = _build_single_eval_task_plan(
                factor_name=str(chosen_factor),
                label_name=str(chosen_label),
                start_date=str(chosen_start),
                end_date=str(chosen_end),
                n_quantiles=int(chosen_nq),
                artifacts_root=artifacts_root,
                factor_nan_policy=str(chosen_pre_snapshot["factor_nan_policy"]),
                label_nan_policy=str(chosen_pre_snapshot["label_nan_policy"]),
                winsorize_method=str(chosen_pre_snapshot["winsorize_method"]),
                standardize=bool(chosen_pre_snapshot["standardize"]),
                min_samples_per_day=int(chosen_pre_snapshot["min_samples_per_day"]),
            )
            _render_task_submit_preview(
                title="提交前确认（详情参数）",
                task_type=str(changed_plan["task_type"]),
                params=dict(changed_plan["params"]) if isinstance(changed_plan["params"], dict) else {},
                script_path=str(changed_plan["script_path"]),
                out_dir=str(changed_plan["out_dir"]),
            )
            matched = find_matching_results(
                param_scope_rows,
                factor_name=chosen_factor,
                label_name=chosen_label,
                n_quantiles=chosen_nq,
                start_date=chosen_start,
                end_date=chosen_end,
                preprocessing_hash=chosen_pre_hash,
            ) if str(chosen_pre_hash) != "any" else []
            if not matched:
                st.warning("未找到匹配参数结果。")
                if st.button("创建评估任务（当前参数）"):
                    _submit_single_eval_task_and_notify(
                        task_center,
                        factor_name=chosen_factor,
                        label_name=chosen_label,
                        start_date=chosen_start,
                        end_date=chosen_end,
                        n_quantiles=int(chosen_nq),
                        artifacts_root=artifacts_root,
                        factor_nan_policy=str(chosen_pre_snapshot["factor_nan_policy"]),
                        label_nan_policy=str(chosen_pre_snapshot["label_nan_policy"]),
                        winsorize_method=str(chosen_pre_snapshot["winsorize_method"]),
                        standardize=bool(chosen_pre_snapshot["standardize"]),
                        min_samples_per_day=int(chosen_pre_snapshot["min_samples_per_day"]),
                    )
            else:
                matched_latest = matched[0]
                st.info(f"命中已有结果: {matched_latest.get('result_id')}")
                if st.button("查看已有结果（当前参数）"):
                    selected_result_id = str(matched_latest.get("result_id", selected_result_id))
                    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
                        st.query_params["result_id"] = str(selected_result_id)
                if st.button("重新运行（当前参数）"):
                    rerun_snapshot_raw = matched_latest.get("preprocessing_snapshot")
                    if not _row_preprocessing_complete(matched_latest):
                        st.warning("命中结果为 legacy 预处理上下文，无法无损复跑。请先选择非 legacy 结果。")
                        rerun_snapshot = None
                    else:
                        rerun_snapshot = _normalize_preprocessing_snapshot(
                            dict(rerun_snapshot_raw) if isinstance(rerun_snapshot_raw, dict) and rerun_snapshot_raw else chosen_pre_snapshot
                        )
                    if rerun_snapshot is not None:
                        _submit_single_eval_task_and_notify(
                            task_center,
                            factor_name=str(chosen_factor),
                            label_name=str(chosen_label),
                            start_date=str(chosen_start),
                            end_date=str(chosen_end),
                            n_quantiles=int(chosen_nq),
                            artifacts_root=artifacts_root,
                            factor_nan_policy=str(rerun_snapshot["factor_nan_policy"]),
                            label_nan_policy=str(rerun_snapshot["label_nan_policy"]),
                            winsorize_method=str(rerun_snapshot["winsorize_method"]),
                            standardize=bool(rerun_snapshot["standardize"]),
                            min_samples_per_day=int(rerun_snapshot["min_samples_per_day"]),
                            allow_reuse=False,
                            created_message="已创建重新运行任务",
                        )

    if st.button("发起单因子评估（当前详情参数）"):
        if not _row_preprocessing_complete(selected):
            st.warning("当前结果为 legacy 预处理上下文，缺少完整快照，无法无损复跑。")
            return
        selected_validate_errors = validate_task_params(
            task_param_context,
            factor_name=str(selected.get("factor_name", "")),
            label_name=str(selected.get("label_name", "")),
            start_date=str(selected.get("start_date", "")),
            end_date=str(selected.get("end_date", "")),
            n_quantiles=int(selected.get("n_quantiles", 0) or 10),
        )
        if selected_validate_errors:
            st.warning("任务参数校验失败，无法提交。")
            st.code("\n".join([f"- {x}" for x in selected_validate_errors]))
        else:
            _submit_single_eval_task_and_notify(
                task_center,
                factor_name=str(selected.get("factor_name", "")),
                label_name=str(selected.get("label_name", "")),
                start_date=str(selected.get("start_date", "")),
                end_date=str(selected.get("end_date", "")),
                n_quantiles=int(selected.get("n_quantiles", 0) or 10),
                artifacts_root=artifacts_root,
                factor_nan_policy=str(selected_pre_snapshot["factor_nan_policy"]),
                label_nan_policy=str(selected_pre_snapshot["label_nan_policy"]),
                winsorize_method=str(selected_pre_snapshot["winsorize_method"]),
                standardize=bool(selected_pre_snapshot["standardize"]),
                min_samples_per_day=int(selected_pre_snapshot["min_samples_per_day"]),
            )

    cols = st.columns(4)
    cols[0].metric("Factor", str(selected.get("factor_name", "")))
    cols[1].metric("Label", str(selected.get("label_name", "")))
    cols[2].metric("Date Range", f"{selected.get('start_date', '')} ~ {selected.get('end_date', '')}")
    cols[3].metric("Generated At", str(selected.get("generated_at", "")))

    versions = versions_for_group(index, str(selected.get("group_key", "")))
    version_label_to_id: dict[str, str] = {}
    for v in versions:
        rid = str(v.get("result_id", ""))
        generated_at = str(v.get("generated_at", ""))
        is_latest = bool(v.get("is_latest", False))
        label = f"{generated_at} | {rid}" + (" | latest" if is_latest else "")
        version_label_to_id[label] = rid
    version_labels = list(version_label_to_id.keys())
    default_version_label = next((k for k, rid in version_label_to_id.items() if rid == str(selected_result_id)), None)
    if default_version_label is None and version_labels:
        default_version_label = version_labels[0]

    st.markdown("**版本切换**")
    chosen_version_label = st.selectbox(
        "同参数组合历史版本",
        options=version_labels,
        index=(version_labels.index(default_version_label) if (default_version_label in version_labels) else 0),
    )
    chosen_version_id = version_label_to_id.get(chosen_version_label, str(selected_result_id))
    if chosen_version_id != str(selected_result_id):
        selected = allowed_rows_dict.get(chosen_version_id) or all_rows_dict.get(chosen_version_id) or next(
            (v for v in versions if str(v.get("result_id", "")) == chosen_version_id),
            selected,
        )
        selected_result_id = chosen_version_id
    if str(st.query_params.get("result_id", "")) != str(selected_result_id):
        st.query_params["result_id"] = str(selected_result_id)
    context = build_detail_context(selected)
    st.markdown(
        f"**当前版本**: `{context['result_id']}`  \n"
        f"**研究上下文**: `{context['factor_name']} | {context['label_name']} | {context['start_date']}~{context['end_date']}`  \n"
        f"**生成时间**: `{context['generated_at']}`"
    )
    with st.expander("版本上下文（调试/核对）", expanded=False):
        st.code(context["group_key"] or "(empty)")

    m = selected.get("summary_metrics", {})

    _markdown_allow_html(f"**{term_with_help('核心摘要卡片', 'IC IR')}**")
    cols2 = st.columns(6)
    cols2[0].metric("IC IR", format_metric_value("ic_ir", m.get("ic_ir")))
    cols2[1].metric("Mean IC", format_metric_value("mean_ic", m.get("mean_ic")))
    cols2[2].metric("Spread IR", format_metric_value("spread_ir", m.get("spread_ir")))
    cols2[3].metric("Avg Coverage", format_metric_value("avg_daily_coverage", m.get("avg_daily_coverage")))
    cols2[4].metric("Coverage Days", format_metric_value("coverage_days", m.get("coverage_days")))
    cols2[5].metric("Valid Days", format_metric_value("valid_days", m.get("valid_days")))

    st.markdown("**详情导出（PNG/PDF/Markdown）**")
    export_bundle = build_single_factor_export_bundle(selected)
    export_cols = st.columns(3)
    factor_label = str(selected.get("factor_name", "factor"))
    rid_label = str(selected.get("result_id", "result"))
    safe_name = f"{factor_label}_{rid_label}"
    export_cols[0].download_button(
        "导出详情 PNG",
        data=export_bundle["png"],
        file_name=f"{safe_name}.png",
        mime="image/png",
    )
    export_cols[1].download_button(
        "导出详情 PDF",
        data=export_bundle["pdf"],
        file_name=f"{safe_name}.pdf",
        mime="application/pdf",
    )
    export_cols[2].download_button(
        "导出详情 Markdown",
        data=export_bundle["markdown"],
        file_name=f"{safe_name}.md",
        mime="text/markdown",
    )

    st.markdown("**Research Session**")
    session_store_dir = Path(str(artifacts_root)) / "panel"
    sessions = load_research_sessions(store_dir=session_store_dir)
    detail_params_snapshot = {
        "factor_name": str(selected.get("factor_name", "")),
        "label_name": str(selected.get("label_name", "")),
        "start_date": str(selected.get("start_date", "")),
        "end_date": str(selected.get("end_date", "")),
        "n_quantiles": int(selected.get("n_quantiles", 0) or 0),
        "preprocessing_hash": str(selected.get("preprocessing_hash", "")),
    }
    if st.button("创建 Session 并加入当前结果"):
        created = create_research_session(
            store_dir=session_store_dir,
            name=f"{selected.get('factor_name', 'factor')}_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}",
            description="created_from_detail",
        )
        created_id = str(created.get("session_id", ""))
        sessions = attach_result_to_session(store_dir=session_store_dir, session_id=created_id, result=selected)
        sessions = attach_params_snapshot_to_session(
            store_dir=session_store_dir,
            session_id=created_id,
            params=detail_params_snapshot,
            source="detail_page",
            linked_result_id=str(selected.get("result_id", "")),
        )
        st.info(f"已创建 session: {created.get('name')} ({created.get('session_id')})")
    if sessions:
        session_options = [f"{s.get('name','')} | {s.get('session_id','')}" for s in sessions]
        chosen_session_label = st.selectbox("选择已有 Session", options=session_options, index=0)
        chosen_session_id = chosen_session_label.split("|")[-1].strip()
        if st.button("加入选中 Session"):
            sessions = attach_result_to_session(store_dir=session_store_dir, session_id=chosen_session_id, result=selected)
            st.info(f"已加入 session: {chosen_session_id}")
        if st.button("将当前参数快照加入 Session"):
            sessions = attach_params_snapshot_to_session(
                store_dir=session_store_dir,
                session_id=chosen_session_id,
                params=detail_params_snapshot,
                source="detail_page",
                linked_result_id=str(selected.get("result_id", "")),
            )
            st.info(f"已写入参数快照: {chosen_session_id}")

        task_rows = task_center.list_tasks()
        task_labels = [
            f"{str(t.get('created_at',''))} | {str(t.get('task_type',''))} | {str(t.get('status',''))} | {str(t.get('task_id',''))}"
            for t in task_rows
            if str(t.get("task_id", ""))
        ]
        if task_labels:
            chosen_task_label = st.selectbox("选择任务加入 Session", options=task_labels, index=0)
            chosen_task_id = chosen_task_label.split("|")[-1].strip()
            selected_task = next((t for t in task_rows if str(t.get("task_id", "")) == chosen_task_id), None)
            if st.button("将选中任务加入 Session") and isinstance(selected_task, dict):
                sessions = attach_task_to_session(store_dir=session_store_dir, session_id=chosen_session_id, task=selected_task)
                st.info(f"已加入任务: {chosen_task_id}")
        session_df = pd.DataFrame(
            [
                {
                    "session_id": s.get("session_id"),
                    "name": s.get("name"),
                    "result_count": len(s.get("result_ids", [])),
                    "task_count": len(s.get("task_ids", [])),
                    "params_count": len(s.get("params_snapshots", [])),
                    "updated_at_utc": s.get("updated_at_utc"),
                }
                for s in sessions
            ]
        )
        st.dataframe(session_df, use_container_width=True, hide_index=True)
    else:
        st.info("暂无 session。")

    st.markdown("**因子标签体系（轻量）**")
    tag_presets = [
        "momentum",
        "reversal",
        "quality",
        "value",
        "volatility",
        "liquidity",
        "size",
        "growth",
    ]
    factor_name = str(selected.get("factor_name", ""))
    current_tags = factor_tags_map.get(factor_name, [])
    tag_options = sorted({str(x) for x in tag_presets + current_tags if str(x)})
    chosen_tags = st.multiselect("当前因子标签", options=tag_options, default=current_tags)
    if st.button("保存当前因子标签"):
        factor_tags_map = upsert_factor_tags(store_dir=tag_store_dir, factor_name=factor_name, tags=[str(x) for x in chosen_tags])
        st.info(f"已保存标签: {factor_name} -> {','.join(factor_tags_map.get(factor_name, []))}")

    _markdown_allow_html(f"**{term_with_help('TopK 回测联动（默认模板）', '回测联动')}**")
    bt_col1, bt_col2, bt_col3, bt_col4 = st.columns(4)
    bt_k = int(bt_col1.number_input("回测参数: TopK", min_value=1, value=20, step=1))
    bt_rebalance = bt_col2.selectbox("回测参数: 调仓频率", options=["weekly", "daily"], index=0)
    bt_max_weight = float(bt_col3.number_input("回测参数: 单仓上限", min_value=0.01, max_value=1.0, value=0.2, step=0.01))
    bt_mode = bt_col4.selectbox(
        "回测参数: 排序方向",
        options=["desc(高分优先)", "asc(低分优先)"],
        index=0,
    )
    bt_ascending = bt_mode.startswith("asc")
    if st.button("发起 TopK 回测（当前详情）"):
        task, reused = _submit_topk_backtest_task(
            task_center,
            factor_name=str(selected.get("factor_name", "")),
            label_name=str(selected.get("label_name", "")),
            start_date=str(selected.get("start_date", "")),
            end_date=str(selected.get("end_date", "")),
            n_quantiles=int(selected.get("n_quantiles", 0) or 0),
            preprocessing_hash=str(selected.get("preprocessing_hash", "")),
            artifacts_root=artifacts_root,
            k=int(bt_k),
            rebalance_freq=str(bt_rebalance),
            ascending=bool(bt_ascending),
            max_position_weight=float(bt_max_weight),
        )
        if reused == "running":
            st.info(f"命中运行中任务，已复用: {task.get('task_id')}")
        elif reused == "success":
            st.info(f"命中成功结果，已复用任务: {task.get('task_id')}")
        else:
            st.info(f"已创建 TopK 回测任务: {task.get('task_id')}")
        task_center.tick()

    linked_backtests = selected.get("linked_backtests", [])
    if not isinstance(linked_backtests, list):
        linked_backtests = []
    st.markdown("**当前因子已关联回测**")
    linked_df = build_backtest_table([bt for bt in linked_backtests if isinstance(bt, dict)])
    if linked_df.empty:
        st.info("当前因子/区间暂无已关联回测。")
    else:
        st.dataframe(format_dataframe_for_display(linked_df), use_container_width=True, hide_index=True)

    st.markdown("**多回测比较（因子内/跨因子）**")
    all_backtests = index.get("backtests", [])
    if not isinstance(all_backtests, list):
        all_backtests = []
    factor_bt_options = sorted({str(bt.get("factor_name", "")) for bt in all_backtests if str(bt.get("factor_name", ""))})
    default_bt_factors = [str(selected.get("factor_name", ""))] if str(selected.get("factor_name", "")) in factor_bt_options else []
    cmp_col1, cmp_col2 = st.columns(2)
    cmp_factors = cmp_col1.multiselect("比较回测: 因子", options=factor_bt_options, default=default_bt_factors)
    cmp_scope = cmp_col2.selectbox("比较回测: 区间范围", options=["仅当前研究区间", "全部区间"], index=0)
    bt_candidates: list[dict[str, object]] = []
    for bt in all_backtests:
        if not isinstance(bt, dict):
            continue
        if cmp_factors and str(bt.get("factor_name", "")) not in set(str(x) for x in cmp_factors):
            continue
        if cmp_scope == "仅当前研究区间":
            if str(bt.get("start", "")) != str(selected.get("start_date", "")):
                continue
            if str(bt.get("end", "")) != str(selected.get("end_date", "")):
                continue
        bt_candidates.append(bt)
    bt_candidates.sort(key=lambda x: str(x.get("generated_at", "")), reverse=True)
    option_map = {build_backtest_option_label(bt): bt for bt in bt_candidates}
    option_labels = list(option_map.keys())
    default_bt_labels = option_labels[: min(3, len(option_labels))]
    selected_bt_labels = st.multiselect("选择回测结果用于比较", options=option_labels, default=default_bt_labels)
    chosen_backtests = [option_map[x] for x in selected_bt_labels if x in option_map]
    if len(chosen_backtests) < 2:
        st.info("请选择至少 2 条回测结果进行比较。")
    else:
        bt_compare_table = build_backtest_table(chosen_backtests)
        st.dataframe(format_dataframe_for_display(bt_compare_table), use_container_width=True, hide_index=True)
        bt_wide = build_equity_compare_wide(chosen_backtests, max_points=1200)
        if bt_wide.empty or len(bt_wide.columns) <= 1:
            st.info("所选回测缺少 equity_curve 数据。")
        else:
            st.line_chart(bt_wide.set_index("trade_date"))

    show_detail_artifacts = True
    toggle_fn = getattr(st, "toggle", None)
    if callable(toggle_fn):
        show_detail_artifacts = bool(toggle_fn("加载详情图表与明细产物", value=False))
    if not show_detail_artifacts:
        st.info("详情图表按需加载。开启“加载详情图表与明细产物”后再读取 parquet。")
        return

    artifacts = load_detail_artifacts(selected)
    daily_ic_df = build_daily_ic_chart_df(artifacts["daily_ic"])
    rolling_ic_df = build_rolling_ic_chart_df(artifacts["rolling_ic"])
    quantile_df = build_quantile_returns_chart_df(artifacts["daily_quantile_returns"])
    spread_df = build_spread_chart_df(artifacts["daily_spread"])
    coverage_df = build_coverage_timeline_df(artifacts["daily_load_stats"])
    factor_dist_hist = build_factor_distribution_hist_df(artifacts["factor_distribution"])
    ic_hist_df = build_ic_histogram_df(artifacts["daily_ic"])

    chart_col1, chart_col2 = st.columns(2)
    _column_markdown_allow_html(chart_col1, f"**{term_with_help('Daily IC / Rank IC', 'IC')}**")
    if daily_ic_df.empty:
        chart_col1.info(missing_artifact_message("daily_ic.parquet"))
    else:
        chart_col1.line_chart(daily_ic_df.set_index("trade_date"))
    _column_markdown_allow_html(chart_col2, f"**{term_with_help('Rolling IC', 'Rolling IC')}**")
    if rolling_ic_df.empty:
        chart_col2.info(missing_artifact_message("rolling_ic.parquet"))
    else:
        chart_col2.line_chart(rolling_ic_df.set_index("trade_date"))

    chart_col3, chart_col4 = st.columns(2)
    _column_markdown_allow_html(chart_col3, f"**{term_with_help('Quantile Returns', 'Quantile Returns')}**")
    if quantile_df.empty:
        chart_col3.info(missing_artifact_message("daily_quantile_returns.parquet"))
    else:
        chart_col3.line_chart(quantile_df.set_index("trade_date"))
    chart_col4.markdown("**Spread 曲线**")
    if spread_df.empty:
        chart_col4.info(missing_artifact_message("daily_spread.parquet"))
    else:
        chart_col4.line_chart(spread_df.set_index("trade_date"))

    chart_col5, chart_col6 = st.columns(2)
    _column_markdown_allow_html(chart_col5, f"**{term_with_help('Coverage Timeline', 'Coverage')}**")
    if coverage_df.empty:
        chart_col5.info(missing_artifact_message("daily_load_stats.parquet"))
    else:
        c = coverage_df[["trade_date", "coverage_ratio"]].copy()
        chart_col5.line_chart(c.set_index("trade_date"))
    chart_col6.markdown("**Factor Distribution (Quantile 平均样本数)**")
    if factor_dist_hist.empty:
        chart_col6.info(missing_artifact_message("factor_distribution.parquet"))
    else:
        chart_col6.bar_chart(factor_dist_hist.set_index("quantile")["n"])

    st.markdown("**IC Histogram**")
    if ic_hist_df.empty:
        st.info(missing_artifact_message("daily_ic.parquet"))
    else:
        st.bar_chart(ic_hist_df.set_index("bin")["count"])

    st.markdown("**历史版本列表**")
    version_df = pd.DataFrame(
        [
            {
                "result_id": v.get("result_id"),
                "generated_at": v.get("generated_at"),
                "is_latest": v.get("is_latest"),
                "artifact_root": v.get("artifact_root"),
            }
            for v in versions
        ]
    )
    st.dataframe(version_df, use_container_width=True, hide_index=True)

    st.markdown("**原始产物入口**")
    paths = selected.get("artifact_paths", {})
    path_df = pd.DataFrame([{"artifact": k, "path": v} for k, v in paths.items()])
    st.dataframe(path_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
