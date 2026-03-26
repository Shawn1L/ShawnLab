from __future__ import annotations

import importlib.util
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

_MODULE_CACHE = None


class _TestTaskCenter:
    def __init__(self):
        self.max_concurrent = 2
        self._tasks: list[dict[str, Any]] = []
        self._seq = 0

    def tick(self):
        return None

    def set_max_concurrent(self, value: int):
        self.max_concurrent = int(value)

    def submit_task(self, *, task_type: str, params: dict[str, Any], command: list[str], artifact_path: str = "", allow_reuse: bool = True):
        self._seq += 1
        task = {
            "task_id": f"t_{self._seq}",
            "task_type": str(task_type),
            "status": "queued",
            "params": dict(params),
            "command": [str(x) for x in command],
            "artifact_path": str(artifact_path),
            "created_at": "2026-03-20T00:00:00Z",
            "started_at": "",
            "ended_at": "",
            "retry_count": 0,
            "dedup_hits": 0,
            "error": "",
        }
        self._tasks.insert(0, task)
        return task, None

    def list_tasks(self) -> list[dict[str, Any]]:
        return list(self._tasks)

    def get_task(self, task_id: str):
        for t in self._tasks:
            if str(t.get("task_id", "")) == str(task_id):
                return t
        return None

    def read_task_log(self, task_id: str, *, max_lines: int = 200) -> str:
        return ""

    def retry_task(self, task_id: str):
        src = self.get_task(task_id)
        if not isinstance(src, dict):
            return None
        self._seq += 1
        cloned = dict(src)
        cloned["task_id"] = f"t_{self._seq}"
        cloned["retry_count"] = int(src.get("retry_count", 0) or 0) + 1
        self._tasks.insert(0, cloned)
        return cloned


class _TransitionTaskCenter:
    def __init__(self):
        self.max_concurrent = 2
        self._tasks = [
            {
                "task_id": "t_running",
                "task_type": "single_eval",
                "status": "running",
                "created_at": "2026-03-25T00:00:00Z",
                "started_at": "2026-03-25T00:00:01Z",
                "ended_at": "",
                "retry_count": 0,
                "dedup_hits": 0,
                "artifact_path": "",
                "error": "",
            }
        ]

    def tick(self):
        self._tasks[0]["status"] = "success"
        self._tasks[0]["ended_at"] = "2026-03-25T00:05:00Z"
        return None

    def set_max_concurrent(self, value: int):
        self.max_concurrent = int(value)

    def list_tasks(self) -> list[dict[str, Any]]:
        return list(self._tasks)

    def get_task(self, task_id: str):
        for t in self._tasks:
            if str(t.get("task_id", "")) == str(task_id):
                return t
        return None

    def read_task_log(self, task_id: str, *, max_lines: int = 200) -> str:
        return ""

    def retry_task(self, task_id: str):
        return None


def _load_module(*, use_fake_task_center: bool = True):
    global _MODULE_CACHE
    if _MODULE_CACHE is None:
        script_path = Path("scripts/research_panel.py").resolve()
        module_name = "test_research_panel_page_cached_module"
        spec = importlib.util.spec_from_file_location(module_name, script_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULE_CACHE = module
    module = _MODULE_CACHE
    # Keep tests isolated when reusing cached module object.
    if hasattr(module, "_TASK_CENTERS"):
        module._TASK_CENTERS.clear()
    if use_fake_task_center:
        module._task_center_for_root = lambda artifacts_root: _TestTaskCenter()
    module.build_task_param_context = lambda **kwargs: {
        "available_factors": ["ret_10", "ret_20", "ret_30"],
        "available_labels": ["label_fwd_5", "label_fwd_10"],
        "available_start_date": "2025-01-01",
        "available_end_date": "2025-02-28",
        "default_start_date": "2025-01-01",
        "default_end_date": "2025-01-31",
        "default_n_quantiles": 10,
        "empty_reasons": [],
    }
    return module


def _index_payload() -> dict[str, Any]:
    rows = [
        {
            "result_id": "visible_low",
            "group_key": "g1",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "n_quantiles": 5,
            "generated_at": "2026-03-19T11:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.2,
                "mean_ic": 0.02,
                "spread_ir": 0.1,
                "monotonicity_score": 0.4,
                "avg_daily_coverage": 0.6,
                "coverage_days": 18,
                "valid_days": 10,
            },
            "artifact_paths": {"summary_json": "/tmp/visible_low/summary.json"},
            "artifact_root": "/tmp/visible_low",
            "is_latest": True,
            "version_rank": 1,
        },
        {
            "result_id": "visible_high",
            "group_key": "g2",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "generated_at": "2026-03-19T10:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.5,
                "mean_ic": 0.05,
                "spread_ir": 0.3,
                "monotonicity_score": 0.8,
                "avg_daily_coverage": 0.9,
                "coverage_days": 20,
                "valid_days": 18,
            },
            "artifact_paths": {"summary_json": "/tmp/visible_high/summary.json"},
            "artifact_root": "/tmp/visible_high",
            "is_latest": True,
            "version_rank": 1,
        },
        {
            "result_id": "hidden_legacy",
            "group_key": "g3",
            "factor_name": "ret_30",
            "label_name": "label_fwd_10",
            "start_date": "2024-12-01",
            "end_date": "2024-12-31",
            "n_quantiles": 10,
            "generated_at": "2026-03-18T10:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.9,
                "mean_ic": 0.09,
                "spread_ir": 0.5,
                "monotonicity_score": 0.9,
                "avg_daily_coverage": 0.95,
                "coverage_days": 22,
                "valid_days": 21,
            },
            "artifact_paths": {"summary_json": "/tmp/hidden_legacy/summary.json"},
            "artifact_root": "/tmp/hidden_legacy",
            "is_latest": True,
            "version_rank": 1,
        },
    ]
    return {
        "generated_at_utc": "2026-03-19T12:00:00Z",
        "stats": {
            "factor_result_count": len(rows),
            "batch_summary_count": 0,
            "coverage_report_count": 0,
            "backtest_count": 0,
        },
        "factor_results": rows,
    }


def _index_payload_with_history() -> dict[str, Any]:
    payload = _index_payload()
    hist = {
        "result_id": "visible_high_old",
        "group_key": "g2",
        "factor_name": "ret_20",
        "label_name": "label_fwd_5",
        "start_date": "2025-01-01",
        "end_date": "2025-01-31",
        "n_quantiles": 10,
        "generated_at": "2026-03-18T10:00:00Z",
        "summary_metrics": {
            "ic_ir": 0.3,
            "mean_ic": 0.03,
            "spread_ir": 0.2,
            "monotonicity_score": 0.6,
            "avg_daily_coverage": 0.88,
            "coverage_days": 20,
            "valid_days": 16,
        },
        "artifact_paths": {"summary_json": "/tmp/visible_high_old/summary.json"},
        "artifact_root": "/tmp/visible_high_old",
        "is_latest": False,
        "version_rank": 2,
    }
    payload["factor_results"] = payload["factor_results"] + [hist]
    payload["stats"]["factor_result_count"] = len(payload["factor_results"])
    return payload


class _FakeColumn:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def selectbox(self, label: str, options, index: int = 0, format_func=None):
        return self._st._selectbox(label, options, index)

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self._st._number_input(label, value)

    def multiselect(self, label: str, options, default=None):
        return self._st._multiselect(label, default)

    def date_input(self, label: str, value=None):
        return self._st._date_input(label, value)

    def metric(self, label: str, value):
        self._st.metric(label, value)

    def markdown(self, body: str):
        self._st.markdown(body)

    def info(self, body: str):
        self._st.info(body)

    def warning(self, body: str):
        self._st.warning(body)

    def bar_chart(self, data):
        self._st.bar_chart(data)

    def scatter_chart(self, data, x=None, y=None):
        self._st.scatter_chart(data, x=x, y=y)

    def line_chart(self, data):
        self._st.line_chart(data)

    def button(self, label: str):
        return self._st.button(label)

    def download_button(self, label: str, data: bytes, file_name: str, mime: str):
        return self._st.download_button(label=label, data=data, file_name=file_name, mime=mime)


class _FakeSidebar:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def text_input(self, label: str, value: str = ""):
        return self._st._sidebar_text_input(label, value)

    def button(self, label: str):
        return self._st._sidebar_button(label)


class _FakeStreamlit:
    def __init__(self, *, widget_values: dict[str, Any] | None = None, query_params: dict[str, Any] | None = None):
        self.widget_values = widget_values or {}
        self.query_params = dict(query_params or {})
        self.session_state: dict[str, Any] = {}
        self.sidebar = _FakeSidebar(self)
        self.dataframes: list[pd.DataFrame] = []
        self.downloads: list[dict[str, Any]] = []
        self.metrics: list[tuple[str, Any]] = []
        self.warnings: list[str] = []
        self.infos: list[str] = []
        self.bar_charts: list[Any] = []
        self.scatter_charts: list[tuple[Any, Any, Any]] = []
        self.line_charts: list[Any] = []
        self.codes: list[str] = []

    def _sidebar_text_input(self, label: str, value: str):
        return self.widget_values.get(label, value)

    def _sidebar_button(self, label: str):
        return bool(self.widget_values.get(label, False))

    def _selectbox(self, label: str, options, index: int):
        opts = list(options)
        default = opts[index] if opts else None
        chosen = self.widget_values.get(label, default)
        if chosen in opts:
            return chosen
        return default

    def _number_input(self, label: str, value):
        return self.widget_values.get(label, value)

    def _multiselect(self, label: str, default):
        return self.widget_values.get(label, list(default or []))

    def _date_input(self, label: str, value):
        return self.widget_values.get(label, value)

    def set_page_config(self, **kwargs):
        return None

    def title(self, body: str):
        return None

    def caption(self, body: str):
        return None

    def subheader(self, body: str):
        return None

    def markdown(self, body: str):
        return None

    def info(self, body: str):
        self.infos.append(str(body))

    def warning(self, body: str):
        self.warnings.append(str(body))

    def columns(self, n: int):
        return [_FakeColumn(self) for _ in range(int(n))]

    def dataframe(self, data, **kwargs):
        if hasattr(data, "data"):
            data = data.data
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def download_button(self, label: str, data: bytes, file_name: str, mime: str):
        self.downloads.append(
            {
                "label": label,
                "data": data,
                "file_name": file_name,
                "mime": mime,
            }
        )

    def metric(self, label: str, value):
        self.metrics.append((str(label), value))

    def button(self, label: str):
        return bool(self.widget_values.get(label, False))

    def selectbox(self, label: str, options, index: int = 0):
        return self._selectbox(label, options, index)

    def multiselect(self, label: str, options, default=None):
        return self._multiselect(label, default)

    def bar_chart(self, data):
        self.bar_charts.append(data)

    def scatter_chart(self, data, x=None, y=None):
        self.scatter_charts.append((data, x, y))

    def line_chart(self, data):
        self.line_charts.append(data)

    def expander(self, label: str, expanded: bool = False):
        class _Ctx:
            def __enter__(self_nonlocal):
                return self

            def __exit__(self_nonlocal, exc_type, exc, tb):
                return False

        return _Ctx()

    def code(self, body: str):
        self.codes.append(str(body))


def test_task_center_for_root_reuses_session_state_instance(monkeypatch):
    module = _load_module(use_fake_task_center=False)
    fake_st = _FakeStreamlit()
    monkeypatch.setattr(module, "st", fake_st)

    first = module._task_center_for_root("artifacts")  # type: ignore[attr-defined]
    second = module._task_center_for_root("artifacts")  # type: ignore[attr-defined]

    assert first is second
    assert fake_st.session_state[module._TASK_CENTERS_SESSION_KEY][str(Path("artifacts").resolve())] is first


def test_main_auto_refreshes_index_when_single_eval_completes(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit()
    center = _TransitionTaskCenter()
    refresh_calls: list[bool] = []

    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)

    def _fake_load_factor_result_index(*, artifacts_root="artifacts", index_path=None, refresh=False):
        refresh_calls.append(bool(refresh))
        return _index_payload()

    monkeypatch.setattr(module, "load_factor_result_index", _fake_load_factor_result_index)
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    module.main()

    assert refresh_calls
    assert refresh_calls[0] is True


def test_page_flow_filters_overview_and_updates_query_params(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.8,
            "低覆盖率处理": "hide",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    module.main()

    overview_df = fake_st.dataframes[0]
    assert overview_df["result_id"].tolist() == ["visible_high"]
    assert fake_st.query_params["low_coverage_mode"] == "hide"
    assert fake_st.query_params["min_coverage"] == "0.8"
    assert fake_st.query_params["result_id"] == "visible_high"
    assert any(label == "Factor" and value == "ret_20" for label, value in fake_st.metrics)
    assert fake_st.downloads[0]["file_name"] == "factor_overview_filtered.csv"
    csv_text = fake_st.downloads[0]["data"].decode("utf-8-sig")
    assert "%" not in csv_text
    assert "0.9" in csv_text
    assert len(fake_st.bar_charts) == 1
    assert len(fake_st.scatter_charts) == 0


def test_page_flow_does_not_allow_hidden_query_result(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "mean_ic",
            "最小有效天数": 0,
            "因子": ["ret_20", "ret_10"],
            "标签": ["label_fwd_5"],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
        },
        query_params={"result_id": "hidden_legacy"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    module.main()

    overview_df = fake_st.dataframes[0]
    assert overview_df["result_id"].tolist() == ["visible_high", "visible_low"]
    assert fake_st.query_params["result_id"] == "visible_high"
    assert any(label == "Factor" and value == "ret_20" for label, value in fake_st.metrics)
    assert not fake_st.warnings
    assert len(fake_st.codes) >= 1


def test_page_flow_version_switch_updates_query_and_loads_selected_version(monkeypatch):
    module = _load_module()
    captured_loaded_ids: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "同参数组合历史版本": "2026-03-18T10:00:00Z | visible_high_old",
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload_with_history())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: [r for r in payload["factor_results"] if bool(r.get("is_latest"))])
    monkeypatch.setattr(
        module,
        "versions_for_group",
        lambda payload, group_key: [r for r in payload["factor_results"] if str(r.get("group_key")) == str(group_key)],
    )

    def _fake_load_detail(record):
        captured_loaded_ids.append(str(record.get("result_id", "")))
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)

    module.main()

    assert fake_st.query_params["result_id"] == "visible_high_old"
    assert captured_loaded_ids[-1] == "visible_high_old"


def test_page_flow_allows_historical_deep_link_in_visible_group(monkeypatch):
    module = _load_module()
    captured_loaded_ids: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
        },
        query_params={"result_id": "visible_high_old"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload_with_history())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: [r for r in payload["factor_results"] if bool(r.get("is_latest"))])
    monkeypatch.setattr(
        module,
        "versions_for_group",
        lambda payload, group_key: [r for r in payload["factor_results"] if str(r.get("group_key")) == str(group_key)],
    )

    def _fake_load_detail(record):
        captured_loaded_ids.append(str(record.get("result_id", "")))
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)

    module.main()

    assert fake_st.query_params["result_id"] == "visible_high_old"
    assert captured_loaded_ids[-1] == "visible_high_old"


def test_page_flow_param_switch_does_not_escape_visible_scope(monkeypatch):
    module = _load_module()
    captured_loaded_ids: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.8,
            "低覆盖率处理": "hide",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "参数: 因子": "ret_30",
        },
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    def _fake_load_detail(record):
        captured_loaded_ids.append(str(record.get("result_id", "")))
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)
    module.main()

    assert fake_st.query_params["result_id"] == "visible_high"
    assert captured_loaded_ids[-1] == "visible_high"


def test_batch_task_shortcut_blocks_when_multiple_labels_in_filtered_view(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2024, 12, 1), date(2025, 2, 28)),
            "发起批量评估任务（当前筛选）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    module.main()

    assert any("个标签" in w for w in fake_st.warnings)


def test_batch_task_shortcut_blocks_when_multiple_quantiles_in_filtered_view(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": ["label_fwd_5"],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "发起批量评估任务（当前筛选）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    module.main()

    assert any("个分组数" in w for w in fake_st.warnings)


def test_compare_page_default_factors_follow_summary_metrics_ic_ir(monkeypatch):
    module = _load_module()
    loaded_factors: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "多因子比较",
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])

    def _fake_load_detail(record):
        loaded_factors.append(str(record.get("factor_name", "")))
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame(),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame(),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)
    module.main()

    # _index_payload summary_metrics.ic_ir: ret_30(0.9) > ret_20(0.5) > ret_10(0.2)
    assert loaded_factors[:3] == ["ret_30", "ret_20", "ret_10"]


def test_compare_page_primary_factor_highlight_in_unified_chart(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "多因子比较",
            "主因子（高亮）": "ret_20",
            "比较因子（2-6）": ["ret_10", "ret_20", "ret_30"],
            "Y轴模式": "统一Y轴",
            "比较指标": "rolling_mean_ic",
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])

    def _fake_load_detail(record):
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02", "2025-01-03"], "rolling_mean_ic": [0.1, 0.2]}),
            "daily_quantile_returns": pd.DataFrame(),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame(),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)
    module.main()

    assert len(fake_st.line_charts) >= 1
    first_chart = fake_st.line_charts[0]
    assert "★ ret_20" in list(first_chart.columns)


def test_detail_page_can_submit_topk_backtest_task(monkeypatch):
    module = _load_module()
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "发起 TopK 回测（当前详情）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "bt_task_1"}, None

    monkeypatch.setattr(module, "_submit_topk_backtest_task", _fake_submit)

    def _fake_load_detail(record):
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)
    module.main()

    assert captured["factor_name"] == "ret_20"
    assert captured["start_date"] == "2025-01-01"
    assert captured["end_date"] == "2025-01-31"
    assert captured["k"] == 20


def test_detail_page_blocks_single_eval_submit_when_task_resources_unavailable(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "发起单因子评估（当前详情参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": [],
            "available_labels": [],
            "available_start_date": "",
            "available_end_date": "",
            "default_start_date": "",
            "default_end_date": "",
            "default_n_quantiles": 10,
            "empty_reasons": ["mocked-unavailable"],
        },
    )

    called = {"submit": False}

    def _fake_submit(*args, **kwargs):
        called["submit"] = True
        return {"task_id": "never"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )

    module.main()
    assert called["submit"] is False
    assert any("任务参数校验失败" in w for w in fake_st.warnings)


def test_new_single_task_entry_can_submit_unseen_params(monkeypatch):
    module = _load_module()
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "新建任务: 因子": "ret_new",
            "新建任务: 标签": "label_new",
            "新建任务: 分组数": 7,
            "新建任务: 时间区间": (date(2025, 1, 5), date(2025, 1, 25)),
            "提交新建单因子任务": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_new"],
            "available_labels": ["label_new"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-05",
            "default_end_date": "2025-01-25",
            "default_n_quantiles": 7,
            "empty_reasons": [],
        },
    )

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "new_task_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )

    module.main()
    assert captured["factor_name"] == "ret_new"
    assert captured["label_name"] == "label_new"
    assert captured["start_date"] == "2025-01-05"
    assert captured["end_date"] == "2025-01-25"
    assert captured["n_quantiles"] == 7
    assert fake_st.query_params.get("page") == "任务中心"
    assert fake_st.query_params.get("task_id") == "new_task_1"


def test_new_single_task_entry_existing_match_can_rerun(monkeypatch):
    module = _load_module()
    captured: dict[str, Any] = {}
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_hash"] = "h_rerun_ctx"
    payload["factor_results"][1]["preprocessing_snapshot"] = {
        "factor_nan_policy": "drop",
        "label_nan_policy": "keep",
        "winsorize_method": "winsor_pct",
        "standardize": False,
        "min_samples_per_day": 88,
    }
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "新建任务: 因子": "ret_20",
            "新建任务: 标签": "label_fwd_5",
            "新建任务: 分组数": 10,
            "新建任务: 预处理Hash": "h_rerun_ctx",
            "新建任务: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "重新运行该参数（新建入口）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_20"],
            "available_labels": ["label_fwd_5"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "rerun_task_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )

    module.main()
    assert captured["factor_name"] == "ret_20"
    assert captured["allow_reuse"] is False
    assert captured["factor_nan_policy"] == "drop"
    assert captured["label_nan_policy"] == "keep"
    assert captured["winsorize_method"] == "winsor_pct"
    assert captured["standardize"] is False
    assert captured["min_samples_per_day"] == 88
    assert fake_st.query_params.get("page") == "任务中心"
    assert fake_st.query_params.get("task_id") == "rerun_task_1"


def test_new_single_task_entry_rerun_blocks_when_matched_result_is_legacy(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_hash"] = "h_legacy_new_entry"
    payload["factor_results"][1]["preprocessing_complete"] = False
    payload["factor_results"][1]["preprocessing_snapshot"] = {}
    called = {"submit": False}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "新建任务: 因子": "ret_20",
            "新建任务: 标签": "label_fwd_5",
            "新建任务: 分组数": 10,
            "新建任务: 预处理Hash": "h_legacy_new_entry",
            "新建任务: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "重新运行该参数（新建入口）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    def _fake_submit(center, **kwargs):
        called["submit"] = True
        return {"task_id": "should_not_submit"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert called["submit"] is False
    assert any("legacy" in w for w in fake_st.warnings)


def test_normalize_preprocessing_snapshot_parses_standardize_string_values():
    module = _load_module()
    snap_false = module._normalize_preprocessing_snapshot({"standardize": "false"})  # type: ignore[attr-defined]
    snap_zero = module._normalize_preprocessing_snapshot({"standardize": "0"})  # type: ignore[attr-defined]
    snap_true = module._normalize_preprocessing_snapshot({"standardize": "1"})  # type: ignore[attr-defined]
    assert snap_false["standardize"] is False
    assert snap_zero["standardize"] is False
    assert snap_true["standardize"] is True


def test_new_single_task_entry_matching_uses_preprocessing_hash(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][0]["preprocessing_hash"] = "h_pre_1"
    payload["factor_results"][1]["preprocessing_hash"] = "h_pre_2"
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "新建任务: 预处理Hash": "h_pre_2",
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    def _fake_find_matching_results(rows, **kwargs):
        captured["preprocessing_hash"] = kwargs.get("preprocessing_hash")
        return []

    monkeypatch.setattr(module, "find_matching_results", _fake_find_matching_results)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["preprocessing_hash"] == "h_pre_2"


def test_new_single_task_entry_any_hash_does_not_claim_existing_hit(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_hash"] = "h_exist"
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "新建任务: 因子": "ret_20",
            "新建任务: 标签": "label_fwd_5",
            "新建任务: 分组数": 10,
            "新建任务: 预处理Hash": "any",
            "新建任务: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "提交新建单因子任务": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "find_matching_results", lambda *args, **kwargs: [{"result_id": "should_not_be_used"}])

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "new_any_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["factor_name"] == "ret_20"
    assert fake_st.query_params.get("task_id") == "new_any_1"


def test_detail_param_create_task_keeps_current_min_samples(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["summary_metrics"]["min_samples_per_day"] = 77
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "参数: 因子": "ret_10",
            "创建评估任务（当前参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "find_matching_results", lambda *args, **kwargs: [])

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "detail_create_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["min_samples_per_day"] == 77


def test_detail_submit_blocks_when_selected_result_is_legacy_preprocessing(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_complete"] = False
    payload["factor_results"][1]["preprocessing_snapshot"] = {}
    called = {"submit": False}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "发起单因子评估（当前详情参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])

    def _fake_submit(center, **kwargs):
        called["submit"] = True
        return {"task_id": "legacy_block_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert called["submit"] is False
    assert any("legacy" in w for w in fake_st.warnings)


def test_detail_param_rerun_keeps_current_min_samples(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["summary_metrics"]["min_samples_per_day"] = 66
    payload["factor_results"][1]["preprocessing_hash"] = "h_keep"
    payload["factor_results"][1]["preprocessing_complete"] = True
    payload["factor_results"][1]["preprocessing_snapshot"] = {
        "factor_nan_policy": "cross_section_median",
        "label_nan_policy": "drop",
        "winsorize_method": "mad",
        "standardize": True,
        "min_samples_per_day": 66,
    }
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "参数: 分组数": 11,
            "参数: 预处理Hash": "h_keep",
            "重新运行（当前参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "find_matching_results", lambda *args, **kwargs: [{"result_id": "matched_x"}])

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "detail_rerun_1"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["allow_reuse"] is False
    assert captured["min_samples_per_day"] == 66


def test_detail_param_rerun_uses_selected_preprocessing_hash_snapshot(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_hash"] = "h_sel_a"
    payload["factor_results"][1]["preprocessing_snapshot"] = {
        "factor_nan_policy": "cross_section_median",
        "label_nan_policy": "drop",
        "winsorize_method": "mad",
        "standardize": True,
        "min_samples_per_day": 30,
    }
    matched_row = {
        "result_id": "matched_b",
        "preprocessing_hash": "h_sel_b",
        "preprocessing_snapshot": {
            "factor_nan_policy": "drop",
            "label_nan_policy": "keep",
            "winsorize_method": "winsor_pct",
            "standardize": False,
            "min_samples_per_day": 123,
        },
    }
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "参数: 分组数": 11,
            "参数: 预处理Hash": "h_sel_b",
            "重新运行（当前参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "find_matching_results", lambda *args, **kwargs: [matched_row])

    def _fake_submit(center, **kwargs):
        captured.update(kwargs)
        return {"task_id": "detail_rerun_b"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["allow_reuse"] is False
    assert captured["factor_nan_policy"] == "drop"
    assert captured["label_nan_policy"] == "keep"
    assert captured["winsorize_method"] == "winsor_pct"
    assert captured["standardize"] is False
    assert captured["min_samples_per_day"] == 123


def test_detail_param_rerun_blocks_when_matched_result_is_legacy(monkeypatch):
    module = _load_module()
    payload = _index_payload()
    payload["factor_results"][1]["preprocessing_hash"] = "h_legacy"
    payload["factor_results"][1]["preprocessing_complete"] = True
    payload["factor_results"][1]["preprocessing_snapshot"] = {
        "factor_nan_policy": "cross_section_median",
        "label_nan_policy": "drop",
        "winsorize_method": "mad",
        "standardize": True,
        "min_samples_per_day": 30,
    }
    captured = {"submit": False}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "参数: 分组数": 11,
            "参数: 预处理Hash": "h_legacy",
            "重新运行（当前参数）": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "find_matching_results",
        lambda *args, **kwargs: [
            {
                "result_id": "legacy_x",
                "preprocessing_complete": False,
                "preprocessing_snapshot": {},
            }
        ],
    )

    def _fake_submit(center, **kwargs):
        captured["submit"] = True
        return {"task_id": "should_not_submit"}, None

    monkeypatch.setattr(module, "_submit_single_eval_task", _fake_submit)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert captured["submit"] is False
    assert any("legacy" in w for w in fake_st.warnings)


def test_normalize_preprocessing_snapshot_handles_invalid_min_samples():
    module = _load_module()
    fn = module._normalize_preprocessing_snapshot  # type: ignore[attr-defined]
    assert fn({"min_samples_per_day": ""})["min_samples_per_day"] == 30
    assert fn({"min_samples_per_day": "abc"})["min_samples_per_day"] == 30
    assert fn({"min_samples_per_day": None})["min_samples_per_day"] == 30
    assert fn({"min_samples_per_day": -5})["min_samples_per_day"] == 30
    assert fn({"min_samples_per_day": "12"})["min_samples_per_day"] == 12


def test_task_center_page_highlights_task_from_query(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "任务中心",
        },
        query_params={"page": "任务中心", "task_id": "t_2"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})

    center = _TestTaskCenter()
    center.submit_task(task_type="single_eval", params={"factor_name": "ret_10"}, command=["python"], artifact_path="")
    t2, _ = center.submit_task(task_type="single_eval", params={"factor_name": "ret_20"}, command=["python"], artifact_path="")

    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)
    module.main()

    assert fake_st.query_params.get("page") == "任务中心"
    assert fake_st.query_params.get("task_id") == str(t2.get("task_id"))


def test_submit_topk_backtest_task_command_contains_research_context():
    module = _load_module()
    captured: dict[str, Any] = {}

    class _FakeCenter:
        def submit_task(self, **kwargs):
            captured.update(kwargs)
            return {"task_id": "x"}, None

    module._submit_topk_backtest_task(  # type: ignore[attr-defined]
        _FakeCenter(),
        factor_name="ret_20",
        label_name="label_fwd_5",
        start_date="2025-01-01",
        end_date="2025-01-31",
        n_quantiles=10,
        preprocessing_hash="hash123",
        artifacts_root="artifacts",
        k=20,
        rebalance_freq="weekly",
    )
    cmd = [str(x) for x in captured["command"]]
    joined = " ".join(cmd)
    assert "--label_name label_fwd_5" in joined
    assert "--n_quantiles 10" in joined
    assert "--preprocessing_hash hash123" in joined


def test_advanced_page_correlation_uses_aligned_context(monkeypatch):
    module = _load_module()
    loaded_ids: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "高级分析",
            "相关性因子（2-8）": ["ret_10", "ret_20"],
            "相关性上下文: 标签": "label_fwd_5",
            "相关性上下文: 区间": "2025-01-01~2025-01-31",
            "相关性上下文: 分组数": 10,
            "相关性上下文: 预处理Hash": "h1",
        }
    )

    payload = {
        "generated_at_utc": "2026-03-20T00:00:00Z",
        "stats": {"factor_result_count": 3, "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "coverage_reports": [],
        "factor_results": [
            {
                "result_id": "ret10_ctx_a_new",
                "factor_name": "ret_10",
                "label_name": "label_fwd_5",
                "start_date": "2025-01-01",
                "end_date": "2025-01-31",
                "n_quantiles": 10,
                "preprocessing_hash": "h1",
                "generated_at": "2026-03-20T10:00:00Z",
                "summary_metrics": {},
            },
            {
                "result_id": "ret20_ctx_b_new",
                "factor_name": "ret_20",
                "label_name": "label_fwd_10",
                "start_date": "2025-02-01",
                "end_date": "2025-02-28",
                "n_quantiles": 5,
                "preprocessing_hash": "h2",
                "generated_at": "2026-03-20T10:00:00Z",
                "summary_metrics": {},
            },
            {
                "result_id": "ret20_ctx_a_old",
                "factor_name": "ret_20",
                "label_name": "label_fwd_5",
                "start_date": "2025-01-01",
                "end_date": "2025-01-31",
                "n_quantiles": 10,
                "preprocessing_hash": "h1",
                "generated_at": "2026-03-19T10:00:00Z",
                "summary_metrics": {},
            },
        ],
    }

    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda index: index["factor_results"])

    def _fake_load_detail(record):
        loaded_ids.append(str(record.get("result_id", "")))
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02", "2025-01-03"], "ic": [0.1, 0.2]}),
            "rolling_ic": pd.DataFrame(),
            "daily_quantile_returns": pd.DataFrame(),
            "daily_spread": pd.DataFrame(),
            "factor_distribution": pd.DataFrame(),
            "daily_load_stats": pd.DataFrame(),
        }

    monkeypatch.setattr(module, "load_detail_artifacts", _fake_load_detail)
    module.main()
    assert "ret10_ctx_a_new" in loaded_ids
    assert "ret20_ctx_a_old" in loaded_ids
    assert "ret20_ctx_b_new" not in loaded_ids


def test_save_tags_keeps_existing_custom_tags(monkeypatch):
    module = _load_module()
    captured: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "保存当前因子标签": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "load_factor_tags", lambda **kwargs: {"ret_20": ["custom_alpha", "momentum"]})

    def _fake_upsert(**kwargs):
        captured["factor_name"] = kwargs["factor_name"]
        captured["tags"] = list(kwargs["tags"])
        return {"ret_20": list(kwargs["tags"])}

    monkeypatch.setattr(module, "upsert_factor_tags", _fake_upsert)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )

    module.main()
    assert captured["factor_name"] == "ret_20"
    assert "custom_alpha" in captured["tags"]


def test_session_create_attaches_result_and_params_snapshot(monkeypatch):
    module = _load_module()
    called: dict[str, Any] = {}
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "创建 Session 并加入当前结果": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(module, "load_research_sessions", lambda **kwargs: [])

    monkeypatch.setattr(
        module,
        "create_research_session",
        lambda **kwargs: {"session_id": "s1", "name": "s1"},
    )

    def _fake_attach_result(**kwargs):
        called["attach_result_session_id"] = kwargs["session_id"]
        called["attach_result_id"] = kwargs["result"].get("result_id")
        return []

    def _fake_attach_params(**kwargs):
        called["attach_params_session_id"] = kwargs["session_id"]
        called["attach_params_source"] = kwargs["source"]
        called["attach_params_linked_result_id"] = kwargs["linked_result_id"]
        called["attach_params_factor_name"] = kwargs["params"].get("factor_name")
        return []

    monkeypatch.setattr(module, "attach_result_to_session", _fake_attach_result)
    monkeypatch.setattr(module, "attach_params_snapshot_to_session", _fake_attach_params)
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )

    module.main()
    assert called["attach_result_session_id"] == "s1"
    assert called["attach_result_id"] == "visible_high"
    assert called["attach_params_session_id"] == "s1"
    assert called["attach_params_source"] == "detail_page"
    assert called["attach_params_linked_result_id"] == "visible_high"
    assert called["attach_params_factor_name"] == "ret_20"


def test_overview_factor_color_scope_warns_when_selected_too_many(monkeypatch):
    module = _load_module()
    rows = []
    for i in range(12):
        rows.append(
            {
                "result_id": f"r{i}",
                "group_key": f"g{i}",
                "factor_name": f"ret_{i}",
                "label_name": "label_fwd_5",
                "start_date": "2025-01-01",
                "end_date": "2025-01-31",
                "n_quantiles": 10,
                "generated_at": f"2026-03-19T1{i%10}:00:00Z",
                "summary_metrics": {
                    "ic_ir": 0.1 + i * 0.01,
                    "mean_ic": 0.01,
                    "spread_ir": 0.01,
                    "monotonicity_score": 0.5,
                    "avg_daily_coverage": 0.9,
                    "coverage_days": 20,
                    "valid_days": 18,
                },
                "artifact_paths": {"summary_json": f"/tmp/r{i}/summary.json"},
                "artifact_root": f"/tmp/r{i}",
                "is_latest": True,
                "version_rank": 1,
            }
        )
    payload = {
        "generated_at_utc": "2026-03-19T12:00:00Z",
        "stats": {"factor_result_count": len(rows), "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "factor_results": rows,
    }
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [f"ret_{i}" for i in range(12)],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    assert any("最多支持 10 个颜色映射" in w for w in fake_st.warnings)


def test_overview_color_legend_follows_actual_top_bar_factors(monkeypatch):
    module = _load_module()
    captured_markdowns: list[str] = []
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "总览与详情",
            "Coverage阈值": 0.0,
            "低覆盖率处理": "gray",
            "排序指标": "ic_ir",
            "最小有效天数": 0,
            "因子": [],
            "标签": [],
            "分组数": [],
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
        }
    )
    payload = _index_payload()
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "versions_for_group", lambda payload, group_key: [])
    monkeypatch.setattr(
        module,
        "build_overview_chart_data",
        lambda *args, **kwargs: pd.DataFrame(
            {
                "factor_name": ["ret_20", "ret_10"],
                "score": [0.5, 0.2],
                "factor_color": ["#111111", "#222222"],
            }
        ),
    )
    monkeypatch.setattr(module, "_markdown_allow_html", lambda body: captured_markdowns.append(str(body)))
    monkeypatch.setattr(
        module,
        "load_detail_artifacts",
        lambda record: {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        },
    )
    module.main()
    legend = next((x for x in captured_markdowns if "因子颜色映射" in x), "")
    assert "ret_20" in legend and "ret_10" in legend
    assert "ret_30" not in legend
