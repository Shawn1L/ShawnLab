from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd


def _load_module():
    script_path = Path("scripts/research_panel.py").resolve()
    module_name = "test_research_panel_phase3_module"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if hasattr(module, "_TASK_CENTERS"):
        module._TASK_CENTERS.clear()
    return module


def _index_payload() -> dict[str, Any]:
    rows = [
        {
            "result_id": "r1",
            "group_key": "g1",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "preprocessing_hash": "h1",
            "generated_at": "2026-03-20T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.1, "avg_daily_coverage": 0.8, "valid_days": 18},
            "artifact_paths": {},
            "artifact_root": "/tmp/r1",
            "is_latest": True,
        },
        {
            "result_id": "r2",
            "group_key": "g2",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "preprocessing_hash": "h2",
            "generated_at": "2026-03-21T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.4, "mean_ic": 0.04, "spread_ir": 0.2, "avg_daily_coverage": 0.9, "valid_days": 19},
            "artifact_paths": {},
            "artifact_root": "/tmp/r2",
            "is_latest": True,
        },
    ]
    return {
        "generated_at_utc": "2026-03-21T12:00:00Z",
        "stats": {"factor_result_count": len(rows), "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "factor_results": rows,
    }


class _TestTaskCenter:
    max_concurrent = 2

    def __init__(self):
        self._tasks: list[dict[str, Any]] = []
        self._seq = 0

    def tick(self):
        return None

    def set_max_concurrent(self, value: int):
        self.max_concurrent = int(value)

    def list_tasks(self):
        return list(self._tasks)

    def get_task(self, task_id: str):
        return next((x for x in self._tasks if str(x.get("task_id", "")) == str(task_id)), None)

    def read_task_log(self, task_id: str, *, max_lines: int = 120):
        return ""

    def retry_task(self, task_id: str):
        return None

    def submit_task(self, *, task_type: str, params: dict[str, Any], command: list[str], artifact_path: str = "", allow_reuse: bool = True):
        del allow_reuse
        self._seq += 1
        task = {
            "task_id": f"t_{self._seq}",
            "task_type": str(task_type),
            "status": "queued",
            "created_at": "2026-03-25T00:00:00Z",
            "started_at": "",
            "ended_at": "",
            "retry_count": 0,
            "dedup_hits": 0,
            "artifact_path": str(artifact_path),
            "error": "",
            "params": dict(params),
            "command": [str(x) for x in command],
        }
        self._tasks.insert(0, task)
        return task, None


class _FakeTab:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def __enter__(self):
        return self._st

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeColumn:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def __getattr__(self, name: str):
        return getattr(self._st, name)

    def selectbox(self, label: str, options, index: int = 0, format_func=None, key: str | None = None):
        return self._st.selectbox(label, options, index=index, key=key)

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self._st.number_input(label, min_value=min_value, max_value=max_value, value=value, step=step)

    def multiselect(self, label: str, options, default=None):
        return self._st.multiselect(label, options, default=default)

    def date_input(self, label: str, value=None):
        return self._st.date_input(label, value=value)

    def text_input(self, label: str, value: str = ""):
        return self._st.text_input(label, value=value)

    def button(self, label: str):
        return self._st.button(label)

    def markdown(self, body: str):
        self._st.markdown(body)

    def metric(self, label: str, value):
        self._st.metric(label, value)

    def info(self, body: str):
        self._st.info(body)

    def warning(self, body: str):
        self._st.warning(body)

    def line_chart(self, data):
        self._st.line_chart(data)


class _FakeSidebar:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def text_input(self, label: str, value: str = ""):
        return self._st.widget_values.get(label, value)

    def button(self, label: str):
        return bool(self._st.widget_values.get(label, False))

    def radio(self, label: str, options, index: int = 0):
        opts = list(options)
        default = opts[index] if opts else None
        value = self._st.widget_values.get(label, self._st.widget_values.get("页面", default))
        return value if value in opts else default


class _FakeStreamlit:
    def __init__(self, *, widget_values: dict[str, Any] | None = None, query_params: dict[str, Any] | None = None):
        self.widget_values = dict(widget_values or {})
        self.query_params = dict(query_params or {})
        self.session_state: dict[str, Any] = {}
        self.sidebar = _FakeSidebar(self)
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.metrics: list[tuple[str, Any]] = []
        self.line_charts: list[Any] = []
        self.dataframes: list[pd.DataFrame] = []
        self.tab_labels: list[str] = []
        self.selectbox_labels: list[str] = []

    def set_page_config(self, **kwargs):
        return None

    def title(self, body: str):
        return None

    def subheader(self, body: str):
        return None

    def caption(self, body: str):
        return None

    def markdown(self, body: str):
        return None

    def info(self, body: str):
        self.infos.append(str(body))

    def warning(self, body: str):
        self.warnings.append(str(body))

    def metric(self, label: str, value):
        self.metrics.append((str(label), value))

    def dataframe(self, data, **kwargs):
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def line_chart(self, data):
        self.line_charts.append(data)

    def code(self, body: str):
        return None

    def columns(self, n):
        count = int(n) if isinstance(n, int) else len(list(n))
        return [_FakeColumn(self) for _ in range(count)]

    def tabs(self, labels):
        self.tab_labels = [str(x) for x in labels]
        return [_FakeTab(self) for _ in labels]

    def button(self, label: str):
        return bool(self.widget_values.get(label, False))

    def selectbox(self, label: str, options, index: int = 0, format_func=None, key: str | None = None):
        self.selectbox_labels.append(str(label))
        opts = list(options)
        default = opts[index] if opts else None
        if key and str(key) in self.session_state:
            value = self.session_state.get(str(key), default)
        else:
            value = self.widget_values.get(label, default)
        selected = value if value in opts else default
        if key:
            self.session_state[str(key)] = selected
        return selected

    def multiselect(self, label: str, options, default=None):
        return list(self.widget_values.get(label, list(default or [])))

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self.widget_values.get(label, value)

    def date_input(self, label: str, value=None):
        return self.widget_values.get(label, value)

    def text_input(self, label: str, value: str = ""):
        return self.widget_values.get(label, value)

    def expander(self, label: str, expanded: bool = False):
        class _Ctx:
            def __enter__(self_nonlocal):
                return self

            def __exit__(self_nonlocal, exc_type, exc, tb):
                return False

        return _Ctx()


def _mock_detail_artifacts():
    return {
        "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "ic": [0.1], "rank_ic": [0.1]}),
        "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
        "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
        "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
        "factor_distribution": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "n": [10]}),
        "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
    }


def test_phase3_detail_has_three_tabs(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    assert fake_st.tab_labels == ["概览", "表现分析", "高级分析"]


def test_phase3_defaults_to_highest_ic_ir_without_detail_selectbox(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()

    assert fake_st.query_params.get("result_id") == "r2"
    assert "点击行进入详情（兼容模式）" not in fake_st.selectbox_labels


def test_phase3_param_hit_auto_switches_result(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "参数: preprocessing hash": "h2",
        },
        query_params={"result_id": "r1"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    assert fake_st.query_params.get("result_id") == "r2"


def test_phase3_missing_status_can_redirect_to_task_management(monkeypatch):
    module = _load_module()
    center = _TestTaskCenter()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "参数: 时间区间": (date(2030, 1, 1), date(2030, 1, 31)),
            "去任务中心创建": True,
        },
        query_params={"result_id": "r1"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10"],
            "available_labels": ["label_fwd_5"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    assert fake_st.query_params.get("page") == "评估任务管理"
    assert fake_st.query_params.get("task_create_type") == "single_eval"
    assert fake_st.query_params.get("task_factor_name") == "ret_10"

    fake_st.widget_values.update(
        {
            "页面": "评估任务管理",
            "任务参数: 因子": "ret_10",
            "任务参数: label": "label_fwd_5",
            "任务参数: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "任务参数: 分组数": 10,
            "创建单因子评估任务": True,
        }
    )
    module.main()
    created = center.list_tasks()
    assert len(created) == 1
    assert created[0].get("task_type") == "single_eval"
    params = created[0].get("params", {})
    assert isinstance(params, dict)
    assert params.get("factor_name") == "ret_10"
    assert params.get("label_name") == "label_fwd_5"
    assert params.get("start_date") == "2025-01-01"
    assert params.get("end_date") == "2025-01-31"
    assert fake_st.query_params.get("task_id") == "t_1"


def test_phase3_invalid_query_result_id_still_keeps_missing_redirect_flow(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "参数: 时间区间": (date(2030, 1, 1), date(2030, 1, 31)),
            "去任务中心创建": True,
        },
        query_params={"result_id": "missing"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10"],
            "available_labels": ["label_fwd_5"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    assert fake_st.query_params.get("page") == "评估任务管理"
    assert fake_st.query_params.get("task_create_type") == "single_eval"
    assert fake_st.query_params.get("task_factor_name") == "ret_10"


def test_phase3_advanced_analysis_keeps_any_preprocessing_context(monkeypatch):
    module = _load_module()
    rows = [
        {
            "result_id": "r1",
            "group_key": "g1",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "preprocessing_hash": "",
            "generated_at": "2026-03-20T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.1, "avg_daily_coverage": 0.8, "valid_days": 18},
            "artifact_paths": {},
            "artifact_root": "/tmp/r1",
            "is_latest": True,
        },
        {
            "result_id": "r2",
            "group_key": "g2",
            "factor_name": "ret_20",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "preprocessing_hash": "",
            "generated_at": "2026-03-20T11:00:00Z",
            "summary_metrics": {"ic_ir": 0.3, "mean_ic": 0.03, "spread_ir": 0.2, "avg_daily_coverage": 0.9, "valid_days": 19},
            "artifact_paths": {},
            "artifact_root": "/tmp/r2",
            "is_latest": True,
        },
    ]
    payload = {
        "generated_at_utc": "2026-03-21T12:00:00Z",
        "stats": {"factor_result_count": len(rows), "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "factor_results": rows,
    }
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "参数: preprocessing hash": "any",
        },
        query_params={"result_id": "r1"},
    )

    def _fake_detail_artifacts(record: dict[str, Any]):
        rid = str(record.get("result_id", ""))
        if rid == "r1":
            return {
                "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02", "2025-01-03"], "ic": [0.1, 0.2]}),
                "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1], "rolling_mean_rank_ic": [0.1]}),
                "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.1]}),
                "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
                "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
            }
        return {
            "daily_ic": pd.DataFrame({"trade_date": ["2025-01-02", "2025-01-03"], "ic": [0.2, 0.3]}),
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.2], "rolling_mean_rank_ic": [0.2]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "quantile": [1], "avg_label": [0.2]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.2]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "factor_rows": [10], "merged_rows": [8]}),
        }

    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", _fake_detail_artifacts)
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()

    assert not any("上下文内可比较因子不足 2 个" in x for x in fake_st.infos)
    corr_frames = [df for df in fake_st.dataframes if {"ret_10", "ret_20"}.issubset(set(df.columns))]
    assert corr_frames


def test_phase3_task_management_without_source_context_shows_no_prefill_banner(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "评估任务管理",
        },
        query_params={"page": "评估任务管理"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10"],
            "available_labels": ["label_fwd_5"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    assert not any("来源上下文已带入" in x for x in fake_st.infos)


def test_phase5_task_management_can_create_batch_eval_task(monkeypatch):
    module = _load_module()
    center = _TestTaskCenter()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "评估任务管理",
            "任务类型": "批量评估",
            "批量任务参数: 因子": ["ret_10", "ret_20"],
            "批量任务参数: label": "label_fwd_5",
            "批量任务参数: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "批量任务参数: 分组数": 10,
            "创建批量评估任务": True,
        },
        query_params={"page": "评估任务管理"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10", "ret_20", "ret_30"],
            "available_labels": ["label_fwd_5", "label_fwd_10"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    tasks = center.list_tasks()
    assert len(tasks) == 1
    assert tasks[0].get("task_type") == "batch_eval"
    params = tasks[0].get("params", {})
    assert isinstance(params, dict)
    assert params.get("factor_names") == ["ret_10", "ret_20"]
    assert params.get("label_name") == "label_fwd_5"
    assert params.get("start_date") == "2025-01-01"
    assert params.get("end_date") == "2025-01-31"
    assert params.get("n_quantiles") == 10
    assert fake_st.query_params.get("task_id") == "t_1"


def test_phase5_task_management_can_create_coverage_task(monkeypatch):
    module = _load_module()
    center = _TestTaskCenter()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "评估任务管理",
            "任务类型": "Coverage",
            "Coverage任务参数: 时间区间": (date(2025, 2, 1), date(2025, 2, 28)),
            "创建Coverage任务": True,
        },
        query_params={"page": "评估任务管理"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10", "ret_20"],
            "available_labels": ["label_fwd_5"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-02-28",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    tasks = center.list_tasks()
    assert len(tasks) == 1
    assert tasks[0].get("task_type") == "coverage_report"
    params = tasks[0].get("params", {})
    assert isinstance(params, dict)
    assert params.get("start_date") == "2025-02-01"
    assert params.get("end_date") == "2025-02-28"
    assert fake_st.query_params.get("task_id") == "t_1"


def test_phase5_task_type_card_switch_sets_query_and_creates_batch(monkeypatch):
    module = _load_module()
    center = _TestTaskCenter()
    fake_st = _FakeStreamlit(
        widget_values={
            "页面": "评估任务管理",
            "任务类型": "单因子评估",
            "任务类型卡片: 批量评估": True,
            "批量任务参数: 因子": ["ret_10", "ret_30"],
            "批量任务参数: label": "label_fwd_10",
            "批量任务参数: 时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "批量任务参数: 分组数": 10,
            "创建批量评估任务": True,
        },
        query_params={"page": "评估任务管理", "task_create_type": "single_eval"},
    )
    fake_st.session_state["task_create_type_selectbox"] = "单因子评估"
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)
    monkeypatch.setattr(
        module,
        "build_task_param_context",
        lambda **kwargs: {
            "available_factors": ["ret_10", "ret_20", "ret_30"],
            "available_labels": ["label_fwd_5", "label_fwd_10"],
            "available_start_date": "2025-01-01",
            "available_end_date": "2025-01-31",
            "default_start_date": "2025-01-01",
            "default_end_date": "2025-01-31",
            "default_n_quantiles": 10,
            "empty_reasons": [],
        },
    )

    module.main()
    assert fake_st.query_params.get("task_create_type") == "batch_eval"
    tasks = center.list_tasks()
    assert len(tasks) == 1
    assert tasks[0].get("task_type") == "batch_eval"


def test_phase5_task_monitor_table_shows_compact_fields(monkeypatch):
    module = _load_module()
    center = _TestTaskCenter()
    center.submit_task(
        task_type="batch_eval",
        params={
            "factor_names": ["ret_10", "ret_20"],
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
        },
        command=["python", "scripts/evaluate_factor_range.py"],
        artifact_path="",
    )
    fake_st = _FakeStreamlit(
        widget_values={"页面": "评估任务管理"},
        query_params={"page": "评估任务管理"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: center)

    module.main()
    table_df = next(df for df in fake_st.dataframes if "task_type" in df.columns)
    assert table_df.columns.tolist() == [
        "task_id",
        "task_type",
        "status",
        "factor_name / factor_count",
        "label_name",
        "date_range",
        "created_at",
        "actions",
    ]

