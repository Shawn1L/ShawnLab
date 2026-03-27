from __future__ import annotations

import pandas as pd

from qfrf.panel.components.preload_canvas import render_candidate_pool_preload_canvas


class _FakeColumn:
    def __init__(self, st: "_FakeSt"):
        self._st = st

    def metric(self, label: str, value) -> None:
        self._st.metrics.append((str(label), value))


class _FakeSt:
    def __init__(self) -> None:
        self.markdowns: list[str] = []
        self.captions: list[str] = []
        self.metrics: list[tuple[str, object]] = []
        self.dataframes: list[pd.DataFrame] = []
        self.line_charts: list[object] = []

    def markdown(self, body: str) -> None:
        self.markdowns.append(str(body))

    def caption(self, body: str) -> None:
        self.captions.append(str(body))

    def columns(self, n: int):
        return [_FakeColumn(self) for _ in range(int(n))]

    def dataframe(self, data, **kwargs) -> None:
        if isinstance(data, pd.DataFrame):
            self.dataframes.append(data.copy())
        else:
            self.dataframes.append(pd.DataFrame(data))

    def line_chart(self, data) -> None:
        self.line_charts.append(data)


def test_preload_canvas_renders_summary_and_overview_chart() -> None:
    st = _FakeSt()
    df = pd.DataFrame(
        [
            {"factor_name": "ret_10", "label_name": "label_fwd_5", "ic_ir": 0.33, "avg_daily_coverage": 0.80, "valid_days": 21},
            {"factor_name": "ret_20", "label_name": "label_fwd_5", "ic_ir": 0.28, "avg_daily_coverage": 0.76, "valid_days": 19},
            {"factor_name": "ret_30", "label_name": "label_fwd_10", "ic_ir": 0.25, "avg_daily_coverage": 0.72, "valid_days": 18},
        ]
    )
    render_candidate_pool_preload_canvas(
        st_module=st,
        table_df=df,
        filter_summary="factors=all, labels=all",
        pd_module=pd,
    )
    assert any("候选池总览" in x for x in st.markdowns)
    assert any(label == "候选结果数" for label, _ in st.metrics)
    assert len(st.dataframes) >= 1
    assert len(st.line_charts) >= 1
