from __future__ import annotations

from typing import Any

import pandas as pd

from qfrf.panel.components.compare_drawer import render_compare_drawer


class _FakeStreamlit:
    def __init__(self):
        self.infos: list[str] = []
        self.warnings: list[str] = []
        self.dataframes: list[pd.DataFrame] = []
        self.line_charts: list[Any] = []
        self.markdowns: list[str] = []

    def markdown(self, body: str, **kwargs):
        self.markdowns.append(str(body))
        return None

    def info(self, body: str):
        self.infos.append(str(body))

    def warning(self, body: str):
        self.warnings.append(str(body))

    def dataframe(self, data, **kwargs):
        del kwargs
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def line_chart(self, data):
        self.line_charts.append(data)


def test_compare_drawer_contract_returns_insufficient_reason_for_less_than_two_records():
    st = _FakeStreamlit()
    result = render_compare_drawer(
        st=st,
        selected_result_ids=["r1"],
        result_row_map={"r1": {"result_id": "r1", "factor_name": "ret_10"}},
        load_detail_artifacts=lambda rec: {},
        build_comparison_summary=lambda recs: pd.DataFrame(recs),
        build_metric_wide_dataframe=lambda recs, artifacts_by_id, metric_key: pd.DataFrame(),
        build_quantile_returns_chart_df=lambda df: pd.DataFrame(),
    )

    assert isinstance(result, dict)
    assert result.get("rendered") is False
    assert result.get("reason") == "insufficient_selection"
    assert result.get("effective_result_ids") == ["r1"]
    assert any("请至少勾选 2 个结果" in msg for msg in st.infos)


def test_compare_drawer_contract_truncates_to_six_and_returns_effective_ids():
    st = _FakeStreamlit()
    selected_ids = [f"r{i}" for i in range(1, 8)]
    row_map = {
        rid: {"result_id": rid, "factor_name": f"ret_{idx}"}
        for idx, rid in enumerate(selected_ids, start=1)
    }

    def _build_metric_wide_dataframe(recs, artifacts_by_id, metric_key):
        del recs, artifacts_by_id, metric_key
        return pd.DataFrame({"trade_date": ["2025-01-02"], "ret_1": [0.1], "ret_2": [0.2]})

    def _load_detail_artifacts(rec):
        del rec
        return {
            "daily_quantile_returns": pd.DataFrame(
                {"trade_date": ["2025-01-02"], "Q1": [0.1], "Q2": [0.2]}
            )
        }

    result = render_compare_drawer(
        st=st,
        selected_result_ids=selected_ids,
        result_row_map=row_map,
        load_detail_artifacts=_load_detail_artifacts,
        build_comparison_summary=lambda recs: pd.DataFrame(recs),
        build_metric_wide_dataframe=_build_metric_wide_dataframe,
        build_quantile_returns_chart_df=lambda df: df,
    )

    assert result.get("rendered") is True
    assert result.get("reason") == "rendered"
    assert result.get("effective_result_ids") == selected_ids[:6]
    assert any("最多支持勾选 6 个结果" in msg for msg in st.warnings)


def test_compare_canvas_renders_summary_and_three_core_charts():
    st = _FakeStreamlit()
    row_map = {
        "r1": {"result_id": "r1", "factor_name": "ret_10"},
        "r2": {"result_id": "r2", "factor_name": "ret_20"},
    }

    def _build_metric_wide_dataframe(recs, artifacts_by_id, metric_key):
        del recs, artifacts_by_id, metric_key
        return pd.DataFrame({"trade_date": ["2025-01-02"], "ret_10": [0.1], "ret_20": [0.2]})

    def _load_detail_artifacts(rec):
        del rec
        return {
            "daily_quantile_returns": pd.DataFrame(
                {"trade_date": ["2025-01-02"], "Q1": [0.1], "Q2": [0.2]}
            )
        }

    result = render_compare_drawer(
        st=st,
        selected_result_ids=["r1", "r2"],
        result_row_map=row_map,
        load_detail_artifacts=_load_detail_artifacts,
        build_comparison_summary=lambda recs: pd.DataFrame(recs),
        build_metric_wide_dataframe=_build_metric_wide_dataframe,
        build_quantile_returns_chart_df=lambda df: df,
    )

    assert result.get("rendered") is True
    assert len(st.dataframes) >= 1
    assert len(st.line_charts) >= 3
    text = "\n".join(st.markdowns)
    assert "qfrf-term-help-icon" in text
    assert "Rolling IC" in text
