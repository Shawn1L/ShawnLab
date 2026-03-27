from __future__ import annotations

import pandas as pd
from types import SimpleNamespace

from qfrf.panel.pages.analysis_page import (
    _render_analysis_canvas_panel,
    _render_result_stream_panel,
    resolve_analysis_workspace_mode,
)
from qfrf.panel.pages.detail_page import render_detail_page


def test_workspace_mode_preload_when_no_selected_and_no_compare() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id=None,
        compare_queue_ids=[],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "preload"
    assert compare_ids == []


def test_workspace_mode_detail_when_single_selected() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r1",
        compare_queue_ids=["r1"],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "detail"
    assert compare_ids == ["r1"]


def test_workspace_mode_compare_when_queue_has_two_valid_ids() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r1",
        compare_queue_ids=["r1", "r2"],
        available_result_ids=["r1", "r2", "r3"],
    )
    assert mode == "compare"
    assert compare_ids == ["r1", "r2"]


def test_workspace_mode_invalid_compare_queue_does_not_enter_compare() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r2",
        compare_queue_ids=["r2"],
        available_result_ids=["r1", "r2"],
    )
    assert mode == "detail"
    assert compare_ids == ["r2"]


def test_workspace_mode_missing_when_selected_not_available_and_marked_missing() -> None:
    mode, compare_ids = resolve_analysis_workspace_mode(
        selected_result_id="r9",
        compare_queue_ids=[],
        available_result_ids=["r1", "r2"],
        has_missing_state=True,
    )
    assert mode == "missing"
    assert compare_ids == []


class _PanelColumn:
    def __init__(self):
        self.markdowns: list[str] = []
        self.dataframes: list[pd.DataFrame] = []
        self.data_editors: list[pd.DataFrame] = []
        self.created_columns: list[list["_PanelColumn"]] = []
        self.button_labels: list[str] = []
        self.button_keys: list[str] = []
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.captions: list[str] = []

    def markdown(self, body: str):
        self.markdowns.append(str(body))

    def dataframe(self, data, **kwargs):
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def data_editor(self, data, **kwargs):
        if isinstance(data, pd.DataFrame):
            self.data_editors.append(data.copy())
            return data.copy()
        df = pd.DataFrame(data)
        self.data_editors.append(df.copy())
        return df

    def columns(self, spec):
        n = int(spec) if isinstance(spec, int) else len(list(spec))
        cols = [_PanelColumn() for _ in range(n)]
        self.created_columns.append(cols)
        return cols

    def button(self, label: str, key: str | None = None, help: str | None = None):
        self.button_labels.append(str(label))
        if key is not None:
            self.button_keys.append(str(key))
        return False

    def info(self, body: str):
        self.infos.append(str(body))

    def warning(self, body: str):
        self.warnings.append(str(body))

    def caption(self, body: str):
        self.captions.append(str(body))


def test_result_stream_panel_renders_into_passed_column() -> None:
    col = _PanelColumn()
    _render_result_stream_panel(
        container=col,
        table_show_df=pd.DataFrame(
            [
                {"result_id": "r1", "factor_name": "ret_10", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.1, "mean_ic": 0.01, "spread_ir": 0.02, "avg_daily_coverage": 0.9, "valid_days": 20},
                {"result_id": "r2", "factor_name": "ret_20", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.03, "avg_daily_coverage": 0.8, "valid_days": 18},
            ]
        ),
        table_op_df=pd.DataFrame(
            [
                {"result_id": "r1", "factor_name": "ret_10", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.1, "mean_ic": 0.01, "spread_ir": 0.02, "avg_daily_coverage": 0.9, "valid_days": 20},
                {"result_id": "r2", "factor_name": "ret_20", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.03, "avg_daily_coverage": 0.8, "valid_days": 18},
            ]
        ),
        detail_result_id="r1",
        compare_queue_ids=["r2"],
        format_dataframe_for_display=lambda df: df,
        build_result_stream_view=lambda **kwargs: kwargs["table_df"].assign(row_state=["selected", "compare-queued"]),
        op_rows=[
            {"result_id": "r1", "factor_name": "ret_10", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31"},
            {"result_id": "r2", "factor_name": "ret_20", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31"},
        ],
        option_ids=["r1", "r2"],
        on_toggle_compare=lambda rid: (["r2"], False),
        on_apply_compare_selection=lambda ids: (ids, False),
    )
    assert any("结果流" in x for x in col.markdowns)
    assert len(col.data_editors) == 1
    assert not any("对比切换" in x for x in col.markdowns)
    assert list(col.data_editors[0].columns)[0] == ""
    assert col.data_editors[0].iloc[:, 0].tolist() == [False, True]
    assert col.data_editors[0].iloc[:, 0].dtype == bool
    assert "result_id" in col.data_editors[0].columns
    assert "factor_name" in col.data_editors[0].columns


def test_result_stream_panel_embeds_compare_checkbox_in_table_and_updates_queue() -> None:
    class _EditorColumn(_PanelColumn):
        def data_editor(self, data, **kwargs):
            df = data.copy()
            df.iloc[:, 0] = [True, True]
            self.data_editors.append(df.copy())
            return df

    col = _EditorColumn()
    applied: list[list[str]] = []
    _render_result_stream_panel(
        container=col,
        table_show_df=pd.DataFrame(
            [
                {"factor_name": "ret_10", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.1, "mean_ic": 0.01, "spread_ir": 0.02, "avg_daily_coverage": 0.9, "valid_days": 20},
                {"factor_name": "ret_20", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.03, "avg_daily_coverage": 0.8, "valid_days": 18},
            ]
        ),
        table_op_df=pd.DataFrame(
            [
                {"result_id": "r1", "factor_name": "ret_10", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.1, "mean_ic": 0.01, "spread_ir": 0.02, "avg_daily_coverage": 0.9, "valid_days": 20},
                {"result_id": "r2", "factor_name": "ret_20", "label_name": "label_5", "date_range": "2025-01-01~2025-01-31", "ic_ir": 0.2, "mean_ic": 0.02, "spread_ir": 0.03, "avg_daily_coverage": 0.8, "valid_days": 18},
            ]
        ),
        detail_result_id="",
        compare_queue_ids=[],
        format_dataframe_for_display=lambda df: df,
        build_result_stream_view=lambda **kwargs: kwargs["table_df"].assign(row_state=["default", "default"]),
        op_rows=[],
        option_ids=["r1", "r2"],
        on_toggle_compare=lambda rid: ([], False),
        on_apply_compare_selection=lambda ids: (applied.append(ids) or ids, False),
    )
    assert applied == [["r1", "r2"]]


def test_canvas_panel_renders_compare_into_passed_column() -> None:
    col = _PanelColumn()
    called: list[object] = []
    _render_analysis_canvas_panel(
        container=col,
        mode="compare",
        compare_open=False,
        compare_ids=["r1", "r2"],
        row_map={"r1": {"result_id": "r1"}, "r2": {"result_id": "r2"}},
        load_detail_artifacts=lambda record: {},
        build_comparison_summary=lambda records: pd.DataFrame(records),
        build_metric_wide_dataframe=lambda *args, **kwargs: pd.DataFrame({"trade_date": []}),
        build_quantile_returns_chart_df=lambda df: pd.DataFrame({"trade_date": []}),
        render_detail_page=lambda **kwargs: called.append(kwargs["st_module"]),
        detail_kwargs={"st_module": col, "index": {}, "selected_record": None, "all_rows": [], "api": object()},
        render_candidate_pool_preload_canvas=lambda **kwargs: None,
        preload_kwargs={"st_module": col, "table_df": pd.DataFrame(), "filter_summary": "", "pd_module": pd},
    )
    assert any("分析画布" in x for x in col.markdowns)
    assert "关闭对比画布" in col.button_labels


def test_detail_page_uses_state_module_for_query_param_writes() -> None:
    class _DetailColumn(_PanelColumn):
        def __init__(self):
            super().__init__()
            self._button_values = {"去任务中心创建": True}
            self.query_params = lambda: None

        def columns(self, spec):
            n = int(spec) if isinstance(spec, int) else len(list(spec))
            cols = [_DetailColumn() for _ in range(n)]
            self.created_columns.append(cols)
            return cols

        def selectbox(self, label: str, options, index: int = 0, format_func=None):
            opts = list(options)
            return opts[index] if opts else None

        def date_input(self, label: str, value=None):
            return value

        def expander(self, label: str, expanded: bool = False):
            class _Ctx:
                def __enter__(self_nonlocal):
                    return self

                def __exit__(self_nonlocal, exc_type, exc, tb):
                    return False

            return _Ctx()

        def metric(self, label: str, value):
            return None

        def line_chart(self, data):
            return None

        def tabs(self, labels):
            return [self for _ in labels]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def button(self, label: str, key: str | None = None, help: str | None = None):
            self.button_labels.append(str(label))
            return bool(self._button_values.get(label, False))

    col = _DetailColumn()
    state_host = SimpleNamespace(query_params={})
    api = SimpleNamespace(
        build_detail_context=lambda record: record,
        build_coverage_timeline_df=lambda df: pd.DataFrame(),
        build_quantile_returns_chart_df=lambda df: pd.DataFrame(),
        build_rolling_ic_chart_df=lambda df: pd.DataFrame(),
        build_spread_chart_df=lambda df: pd.DataFrame(),
        build_task_param_context=lambda **kwargs: {},
        find_matching_results=lambda rows, **kwargs: [],
        load_detail_artifacts=lambda rec: {},
        missing_artifact_message=lambda name: name,
        pd=pd,
        validate_task_params=lambda ctx, **kwargs: [],
        versions_for_group=lambda index, group_key: [],
    )

    render_detail_page(
        st_module=col,
        state_module=state_host,
        index={},
        selected_record={
            "result_id": "r1",
            "factor_name": "ret_10",
            "label_name": "label_fwd_5",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
            "n_quantiles": 10,
            "group_key": "g1",
            "preprocessing_hash": "",
        },
        all_rows=[],
        api=api,
    )

    assert state_host.query_params.get("page") == "评估任务管理"
    assert state_host.query_params.get("task_create_type") == "single_eval"


def test_detail_page_renders_term_help_markup() -> None:
    class _DetailColumn(_PanelColumn):
        def __init__(self):
            super().__init__()
            self.query_params = {}
            self.metrics: list[tuple[str, object]] = []

        def columns(self, spec):
            n = int(spec) if isinstance(spec, int) else len(list(spec))
            cols = [_DetailColumn() for _ in range(n)]
            self.created_columns.append(cols)
            return cols

        def selectbox(self, label: str, options, index: int = 0, format_func=None):
            opts = list(options)
            return opts[index] if opts else None

        def date_input(self, label: str, value=None):
            return value

        def expander(self, label: str, expanded: bool = False):
            class _Ctx:
                def __enter__(self_nonlocal):
                    return self

                def __exit__(self_nonlocal, exc_type, exc, tb):
                    return False

            return _Ctx()

        def metric(self, label: str, value):
            self.metrics.append((str(label), value))
            return None

        def line_chart(self, data):
            return None

        def tabs(self, labels):
            return [self for _ in labels]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def button(self, label: str, key: str | None = None, help: str | None = None):
            self.button_labels.append(str(label))
            return False

    col = _DetailColumn()
    api = SimpleNamespace(
        build_detail_context=lambda record: record,
        build_coverage_timeline_df=lambda df: pd.DataFrame({"trade_date": ["2025-01-02"], "coverage_ratio": [0.8]}),
        build_quantile_returns_chart_df=lambda df: pd.DataFrame({"trade_date": ["2025-01-02"], "Q5": [0.1]}),
        build_rolling_ic_chart_df=lambda df: pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1]}),
        build_spread_chart_df=lambda df: pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
        build_task_param_context=lambda **kwargs: {},
        find_matching_results=lambda rows, **kwargs: [],
        load_detail_artifacts=lambda rec: {
            "rolling_ic": pd.DataFrame({"trade_date": ["2025-01-02"], "rolling_mean_ic": [0.1]}),
            "daily_quantile_returns": pd.DataFrame({"trade_date": ["2025-01-02"], "Q5": [0.1]}),
            "daily_spread": pd.DataFrame({"trade_date": ["2025-01-02"], "spread_return": [0.1]}),
            "daily_load_stats": pd.DataFrame({"trade_date": ["2025-01-02"], "coverage_ratio": [0.8]}),
        },
        missing_artifact_message=lambda name: name,
        pd=pd,
        validate_task_params=lambda ctx, **kwargs: [],
        versions_for_group=lambda index, group_key: [],
    )

    selected_record = {
        "result_id": "r1",
        "factor_name": "ret_10",
        "label_name": "label_fwd_5",
        "start_date": "2025-01-01",
        "end_date": "2025-01-31",
        "n_quantiles": 10,
        "group_key": "g1",
        "preprocessing_hash": "",
        "summary_metrics": {"ic_ir": 0.1, "mean_ic": 0.01, "spread_ir": 0.02, "avg_daily_coverage": 0.8},
    }

    render_detail_page(
        st_module=col,
        index={},
        selected_record=selected_record,
        all_rows=[selected_record],
        api=api,
    )

    markdowns: list[str] = []
    metrics: list[tuple[str, object]] = []

    def _collect(node):
        markdowns.extend(getattr(node, "markdowns", []))
        metrics.extend(getattr(node, "metrics", []))
        for row in getattr(node, "created_columns", []):
            for subcol in row:
                _collect(subcol)

    _collect(col)
    text = "\n".join(markdowns)
    assert "qfrf-term-help-icon" in text
    assert "Rolling IC" in text
    metric_values = [value for label, value in metrics if str(label).strip() == ""]
    assert metric_values[:4] == ["0.1000", "0.0100", "0.0200", "80.00%"]
    metric_labels = [str(label) for label, _ in metrics]
    assert "IC IR" not in metric_labels
    assert "Mean IC" not in metric_labels
    assert "Spread IR" not in metric_labels
    assert "Avg Coverage" not in metric_labels
