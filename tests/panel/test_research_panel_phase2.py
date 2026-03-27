from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd


def _load_module():
    script_path = Path("scripts/research_panel.py").resolve()
    module_name = "test_research_panel_phase2_module"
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
                "avg_daily_coverage": 0.6,
                "valid_days": 10,
            },
            "artifact_paths": {},
            "artifact_root": "/tmp/visible_low",
            "is_latest": True,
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
                "avg_daily_coverage": 0.9,
                "valid_days": 18,
            },
            "artifact_paths": {},
            "artifact_root": "/tmp/visible_high",
            "is_latest": True,
        },
        {
            "result_id": "label10_only",
            "group_key": "g3",
            "factor_name": "ret_30",
            "label_name": "label_fwd_10",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "generated_at": "2026-03-18T10:00:00Z",
            "summary_metrics": {
                "ic_ir": 0.4,
                "mean_ic": 0.04,
                "spread_ir": 0.2,
                "avg_daily_coverage": 0.7,
                "valid_days": 16,
            },
            "artifact_paths": {},
            "artifact_root": "/tmp/label10_only",
            "is_latest": True,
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


def _index_payload_duplicate_factor() -> dict[str, Any]:
    rows = [
        {
            "result_id": "ret10_a",
            "group_key": "g10a",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "generated_at": "2026-03-19T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.4, "mean_ic": 0.04, "spread_ir": 0.2, "avg_daily_coverage": 0.9, "valid_days": 18},
            "artifact_paths": {},
            "artifact_root": "/tmp/ret10_a",
            "is_latest": True,
        },
        {
            "result_id": "ret10_b",
            "group_key": "g10b",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-02-01",
            "end_date": "2025-02-28",
            "n_quantiles": 10,
            "generated_at": "2026-03-20T10:00:00Z",
            "summary_metrics": {"ic_ir": 0.3, "mean_ic": 0.03, "spread_ir": 0.1, "avg_daily_coverage": 0.85, "valid_days": 17},
            "artifact_paths": {},
            "artifact_root": "/tmp/ret10_b",
            "is_latest": True,
        },
    ]
    return {
        "generated_at_utc": "2026-03-19T12:00:00Z",
        "stats": {"factor_result_count": len(rows), "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "factor_results": rows,
    }


def _index_payload_many(n: int = 7) -> dict[str, Any]:
    rows = []
    for i in range(n):
        rows.append(
            {
                "result_id": f"r{i}",
                "group_key": f"g{i}",
                "factor_name": f"ret_{i}",
                "label_name": "label_fwd_5",
                "start_date": "2025-01-01",
                "end_date": "2025-01-31",
                "n_quantiles": 10,
                "generated_at": f"2026-03-19T10:0{i%10}:00Z",
                "summary_metrics": {"ic_ir": 0.3, "mean_ic": 0.03, "spread_ir": 0.2, "avg_daily_coverage": 0.9, "valid_days": 18},
                "artifact_paths": {},
                "artifact_root": f"/tmp/r{i}",
                "is_latest": True,
            }
        )
    return {
        "generated_at_utc": "2026-03-19T12:00:00Z",
        "stats": {"factor_result_count": len(rows), "batch_summary_count": 0, "coverage_report_count": 0, "backtest_count": 0},
        "factor_results": rows,
    }


class _TestTaskCenter:
    max_concurrent = 2

    def __init__(self):
        self._tasks = [
            {
                "task_id": "t_1",
                "task_type": "single_eval",
                "status": "queued",
                "created_at": "2026-03-25T00:00:00Z",
                "started_at": "",
                "ended_at": "",
                "retry_count": 0,
                "dedup_hits": 0,
                "artifact_path": "",
                "error": "",
                "params": {"factor_name": "ret_10"},
                "command": ["python", "run.py"],
            }
        ]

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


class _FakeColumn:
    def __init__(self, st: "_FakeStreamlit"):
        self._st = st

    def __getattr__(self, name: str):
        return getattr(self._st, name)

    def selectbox(self, label: str, options, index: int = 0, format_func=None):
        return self._st.selectbox(label, options, index=index)

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self._st.number_input(label, min_value=min_value, max_value=max_value, value=value, step=step)

    def multiselect(self, label: str, options, default=None):
        return self._st.multiselect(label, options, default=default)

    def date_input(self, label: str, value=None):
        return self._st.date_input(label, value=value)

    def text_input(self, label: str, value: str = ""):
        return self._st.text_input(label, value=value)

    def metric(self, label: str, value):
        self._st.metric(label, value)

    def markdown(self, body: str):
        self._st.markdown(body)

    def button(self, label: str, key: str | None = None, help: str | None = None):
        return self._st.button(label, key=key, help=help)

    def info(self, body: str):
        self._st.info(body)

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
    def __init__(self, widget_values: dict[str, Any] | None = None, query_params: dict[str, Any] | None = None):
        self.widget_values = dict(widget_values or {})
        self.query_params = dict(query_params or {})
        self.session_state: dict[str, Any] = {}
        self.sidebar = _FakeSidebar(self)
        self.dataframes: list[pd.DataFrame] = []
        self.line_charts: list[Any] = []
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.metrics: list[tuple[str, Any]] = []
        self.markdowns: list[str] = []
        self.button_labels: list[str] = []
        self.button_keys: list[str] = []

    def set_page_config(self, **kwargs):
        return None

    def title(self, body: str):
        return None

    def caption(self, body: str):
        return None

    def subheader(self, body: str):
        return None

    def markdown(self, body: str):
        self.markdowns.append(str(body))

    def info(self, body: str):
        self.infos.append(str(body))

    def warning(self, body: str):
        self.warnings.append(str(body))

    def columns(self, n):
        count = int(n) if isinstance(n, int) else len(list(n))
        return [_FakeColumn(self) for _ in range(count)]

    def dataframe(self, data, **kwargs):
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def metric(self, label: str, value):
        self.metrics.append((str(label), value))

    def line_chart(self, data):
        self.line_charts.append(data)

    def code(self, body: str):
        return None

    def button(self, label: str, key: str | None = None, help: str | None = None):
        self.button_labels.append(str(label))
        if key is not None:
            self.button_keys.append(str(key))
            return bool(self.widget_values.get(str(key), self.widget_values.get(label, False)))
        return bool(self.widget_values.get(label, False))

    def selectbox(self, label: str, options, index: int = 0, format_func=None):
        opts = list(options)
        default = opts[index] if opts else None
        value = self.widget_values.get(label, default)
        return value if value in opts else default

    def multiselect(self, label: str, options, default=None):
        value = self.widget_values.get(label, list(default or []))
        return list(value)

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


def test_phase2_overview_shows_only_8_required_columns(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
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
    compare_buttons = [x for x in fake_st.button_keys if str(x).startswith("compare_toggle:")]
    assert set(compare_buttons) == {
        "compare_toggle:visible_low",
        "compare_toggle:visible_high",
        "compare_toggle:label10_only",
    }
    assert set(fake_st.button_labels).issuperset({"□"})
    assert not any("对比切换" in x for x in fake_st.markdowns)


def test_phase2_label_filter_keeps_first_screen_minimal(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": [],
            "label": ["label_fwd_10"],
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
    compare_buttons = [x for x in fake_st.button_keys if str(x).startswith("compare_toggle:")]
    assert compare_buttons == ["compare_toggle:label10_only"]


def test_phase2_compare_drawer_from_checked_rows(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "compare_toggle:visible_high": True,
            "compare_toggle:visible_low": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())
    monkeypatch.setattr(module, "render_detail_page", lambda **kwargs: None)

    module.main()

    summary_df = next(df for df in fake_st.dataframes if "result_id" in df.columns)
    assert len(summary_df) == 2
    assert len(fake_st.line_charts) == 3


def test_phase2_task_management_route_kept_intact(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={"工作区": "评估任务管理"},
        query_params={"page": "评估任务管理"},
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()

    assert fake_st.query_params.get("page") == "评估任务管理"
    assert any("task_id" in df.columns for df in fake_st.dataframes)


def test_phase2_search_filter_applies_to_overview(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": [],
            "label": [],
            "搜索": "label_fwd_10",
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
    compare_buttons = [x for x in fake_st.button_keys if str(x).startswith("compare_toggle:")]
    assert compare_buttons == ["compare_toggle:label10_only"]
    assert fake_st.query_params.get("search") == "label_fwd_10"


def test_phase2_compare_drawer_warns_when_less_than_two_selected(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "打开对比画布": True,
            "compare_toggle:visible_high": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    assert any("请至少勾选 2 个结果" in msg for msg in fake_st.infos)


def test_phase2_compare_drawer_caps_selection_to_six(monkeypatch):
    module = _load_module()
    payload = _index_payload_many(7)
    selected_ids = [f"r{i}" for i in range(7)]
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 1, 31)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "compare_toggle:r0": True,
            "compare_toggle:r1": True,
            "compare_toggle:r2": True,
            "compare_toggle:r3": True,
            "compare_toggle:r4": True,
            "compare_toggle:r5": True,
            "compare_toggle:r6": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: payload)
    monkeypatch.setattr(module, "latest_factor_results", lambda p: p["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    assert any("最多支持勾选 6 个结果" in msg for msg in fake_st.warnings)
    summary_df = next(df for df in fake_st.dataframes if "result_id" in df.columns)
    assert len(summary_df) == 6


def test_phase2_quantile_compare_uses_stable_labels_for_duplicate_factor_name(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": [],
            "label": [],
            "排序指标": "ic_ir",
            "低覆盖率处理": "gray",
            "Coverage阈值": 0.0,
            "最小有效天数": 0,
            "compare_toggle:ret10_b": True,
            "compare_toggle:ret10_a": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload_duplicate_factor())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    quantile_chart_df = fake_st.line_charts[1]
    cols = list(quantile_chart_df.columns)
    assert "ret_10_x" not in cols and "ret_10_y" not in cols
    assert any(str(c).startswith("ret_10#") for c in cols)


def test_phase2_close_drawer_keeps_filter_state(monkeypatch):
    module = _load_module()
    fake_st = _FakeStreamlit(
        widget_values={
            "工作区": "因子分析",
            "时间区间": (date(2025, 1, 1), date(2025, 2, 28)),
            "因子": ["ret_20"],
            "label": ["label_fwd_5"],
            "排序指标": "ic_ir",
            "低覆盖率处理": "hide",
            "Coverage阈值": 0.7,
            "最小有效天数": 0,
            "compare_toggle:visible_high": True,
            "compare_toggle:visible_low": True,
            "关闭对比画布": True,
        }
    )
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: _index_payload())
    monkeypatch.setattr(module, "latest_factor_results", lambda payload: payload["factor_results"])
    monkeypatch.setattr(module, "load_detail_artifacts", lambda record: _mock_detail_artifacts())
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: _TestTaskCenter())

    module.main()
    assert fake_st.session_state.get("analysis_compare_open") is False
    assert fake_st.query_params.get("low_coverage_mode") == "hide"
    assert fake_st.query_params.get("min_coverage") == "0.7"
