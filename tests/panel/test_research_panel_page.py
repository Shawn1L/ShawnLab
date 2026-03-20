from __future__ import annotations

import importlib.util
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd


def _load_module():
    script_path = Path("scripts/research_panel.py").resolve()
    module_name = f"test_research_panel_page_{uuid.uuid4().hex}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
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
    assert len(fake_st.bar_charts) == 1
    assert len(fake_st.scatter_charts) == 1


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
