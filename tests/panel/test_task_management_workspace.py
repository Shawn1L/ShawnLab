from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from qfrf.panel.components.task_table import render_task_monitor_table
from qfrf.panel.pages.task_management_page import render_task_management_page


class _FakeColumn:
    def __init__(self, st: "_FakeSt", name: str):
        self._st = st
        self.name = name
        self.button_labels: list[str] = []
        self.markdowns: list[str] = []

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self._st.number_input(label, min_value=min_value, max_value=max_value, value=value, step=step)

    def button(self, label: str):
        self.button_labels.append(str(label))
        return self._st.button(label)

    def markdown(self, body: str):
        self.markdowns.append(str(body))
        self._st.markdown(body)

    def metric(self, label: str, value: Any):
        self._st.metric(label, value)


class _FakeSt:
    def __init__(self, widget_values: dict[str, Any] | None = None, query_params: dict[str, Any] | None = None):
        self.widget_values = dict(widget_values or {})
        self.query_params = dict(query_params or {})
        self.session_state: dict[str, Any] = {}
        self.columns_args: list[object] = []
        self.columns_created: list[list[_FakeColumn]] = []
        self.infos: list[str] = []
        self.markdowns: list[str] = []

    def subheader(self, body: str):
        return None

    def info(self, body: str):
        self.infos.append(str(body))

    def markdown(self, body: str):
        self.markdowns.append(str(body))

    def metric(self, label: str, value: Any):
        return None

    def dataframe(self, data, **kwargs):
        return None

    def code(self, body: str):
        return None

    def columns(self, spec):
        self.columns_args.append(spec)
        if isinstance(spec, int):
            n = int(spec)
        else:
            n = len(list(spec))
        cols = [_FakeColumn(self, f"col_{len(self.columns_created)}_{idx}") for idx in range(n)]
        self.columns_created.append(cols)
        return cols

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self.widget_values.get(label, value)

    def button(self, label: str):
        return bool(self.widget_values.get(label, False))

    def selectbox(self, label: str, options, index: int = 0):
        opts = list(options)
        default = opts[index] if opts else None
        value = self.widget_values.get(label, default)
        return value if value in opts else default

    def expander(self, label: str, expanded: bool = False):
        class _Ctx:
            def __enter__(self_nonlocal):
                return self

            def __exit__(self_nonlocal, exc_type, exc, tb):
                return False

        return _Ctx()


class _Center:
    def __init__(self):
        self.max_concurrent = 2
        self._tasks = [
            {
                "task_id": "t_old",
                "task_type": "single_eval",
                "status": "failed",
                "created_at": "2026-03-27T00:00:00Z",
                "started_at": "",
                "ended_at": "",
                "retry_count": 0,
                "dedup_hits": 0,
                "artifact_path": "",
                "error": "x",
                "params": {"factor_name": "ret_10", "label_name": "label_fwd_5", "start_date": "2025-01-01", "end_date": "2025-01-31"},
                "command": ["python", "run.py"],
            }
        ]

    def set_max_concurrent(self, value: int):
        self.max_concurrent = int(value)

    def tick(self):
        return None

    def list_tasks(self):
        return list(self._tasks)

    def get_task(self, task_id: str):
        for t in self._tasks:
            if str(t.get("task_id")) == str(task_id):
                return t
        return None

    def read_task_log(self, task_id: str, *, max_lines: int = 120):
        return ""

    def retry_task(self, task_id: str):
        new_task = dict(self._tasks[0])
        new_task["task_id"] = "t_new"
        new_task["status"] = "queued"
        self._tasks.insert(0, new_task)
        return new_task


def test_task_management_page_uses_left_right_workspace(monkeypatch):
    st = _FakeSt(query_params={"page": "评估任务管理"})
    received_kwargs: list[dict[str, object]] = []

    def _capture_left(**kwargs):
        received_kwargs.append(kwargs)

    def _capture_right(**kwargs):
        received_kwargs.append(kwargs)

    monkeypatch.setattr("qfrf.panel.pages.task_management_page.render_task_monitor_table", _capture_left)
    monkeypatch.setattr("qfrf.panel.pages.task_management_page.render_task_creation_forms", _capture_right)

    render_task_management_page(
        st_module=st,
        center=_Center(),
        selected_task_id=None,
        api=SimpleNamespace(),
        artifacts_root="artifacts",
    )

    assert st.columns_args and st.columns_args[-1] == [3, 2]
    left_col, right_col = st.columns_created[-1]
    assert [x["st_module"] for x in received_kwargs] == [left_col, right_col]
    assert all(x.get("state_module") is st for x in received_kwargs)
    assert "Refresh Index" in right_col.button_labels


def test_task_monitor_retry_auto_focuses_new_task_id():
    st = _FakeSt(
        widget_values={
            "查看任务详情": "t_old",
            "重试该任务": True,
            "并发上限": 2,
        },
        query_params={"task_id": "t_old"},
    )
    center = _Center()

    render_task_monitor_table(st_module=st, center=center, selected_task_id="t_old")
    assert st.query_params.get("task_id") == "t_new"


def test_task_monitor_uses_state_module_for_query_param_writes():
    class _ColumnStateIsolated(_FakeColumn):
        def __init__(self, st: "_FakeSt", name: str):
            super().__init__(st, name)
            self.query_params = lambda: None

        def columns(self, spec):
            return self._st.columns(spec)

        def info(self, body: str):
            self._st.info(body)

        def dataframe(self, data, **kwargs):
            return self._st.dataframe(data, **kwargs)

        def code(self, body: str):
            return self._st.code(body)

        def selectbox(self, label: str, options, index: int = 0):
            return self._st.selectbox(label, options, index=index)

        def expander(self, label: str, expanded: bool = False):
            return self._st.expander(label, expanded=expanded)

        def warning(self, body: str):
            self._st.infos.append(str(body))

    st = _FakeSt(
        widget_values={
            "查看任务详情": "t_old",
            "重试该任务": True,
            "并发上限": 2,
        },
        query_params={"task_id": "t_old"},
    )
    center = _Center()
    col = _ColumnStateIsolated(st, "left")

    render_task_monitor_table(st_module=col, state_module=st, center=center, selected_task_id="t_old")

    assert st.query_params.get("task_id") == "t_new"


def test_task_creation_forms_use_state_module_for_query_params_and_session():
    from qfrf.panel.components.task_forms import render_task_creation_forms

    class _RightColumn(_FakeColumn):
        def __init__(self, st: "_FakeSt", name: str):
            super().__init__(st, name)
            self.query_params = lambda: None
            self.session_state = lambda: None

        def info(self, body: str):
            self._st.info(body)

        def warning(self, body: str):
            self._st.infos.append(str(body))

        def columns(self, spec):
            return self._st.columns(spec)

        def selectbox(self, label: str, options, index: int = 0, key: str | None = None):
            return self._st.selectbox(label, options, index=index)

        def multiselect(self, label: str, options, default=None):
            return list(default or [])

        def date_input(self, label: str, value=None):
            return value

        def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
            return value

    st = _FakeSt(query_params={"task_source": "detail_page", "task_factor_name": "ret_10", "task_create_type": "single_eval"})
    st.session_state["task_create_type_selectbox"] = "批量评估"
    col = _RightColumn(st, "right")

    render_task_creation_forms(
        st_module=col,
        state_module=st,
        center=_Center(),
        api=SimpleNamespace(
            build_task_param_context=lambda **kwargs: {
                "available_factors": ["ret_10"],
                "available_labels": ["label_fwd_5"],
                "default_start_date": "2025-01-01",
                "default_end_date": "2025-01-31",
                "default_n_quantiles": 10,
            },
            validate_task_params=lambda *args, **kwargs: [],
            _submit_single_eval_task=None,
            _submit_batch_eval_task=None,
            _submit_coverage_task=None,
        ),
        artifacts_root="artifacts",
    )

    assert any("来源上下文已带入" in x for x in st.infos)
    assert st.query_params.get("task_create_type") in {"single_eval", "batch_eval", "coverage"}
