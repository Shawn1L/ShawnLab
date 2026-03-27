from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from qfrf.panel.components.task_table import render_task_monitor_table
from qfrf.panel.pages.task_management_page import render_task_management_page


class _FakeColumn:
    def __init__(self, st: "_FakeSt"):
        self._st = st

    def number_input(self, label: str, min_value=None, max_value=None, value=None, step=None):
        return self._st.number_input(label, min_value=min_value, max_value=max_value, value=value, step=step)

    def button(self, label: str):
        return self._st.button(label)

    def markdown(self, body: str):
        self._st.markdown(body)

    def metric(self, label: str, value: Any):
        self._st.metric(label, value)


class _FakeSt:
    def __init__(self, widget_values: dict[str, Any] | None = None, query_params: dict[str, Any] | None = None):
        self.widget_values = dict(widget_values or {})
        self.query_params = dict(query_params or {})
        self.session_state: dict[str, Any] = {}
        self.columns_args: list[object] = []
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
        return [_FakeColumn(self) for _ in range(n)]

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
    calls: list[str] = []
    monkeypatch.setattr("qfrf.panel.pages.task_management_page.render_task_monitor_table", lambda **kwargs: calls.append("left"))
    monkeypatch.setattr("qfrf.panel.pages.task_management_page.render_task_creation_forms", lambda **kwargs: calls.append("right"))

    render_task_management_page(
        st_module=st,
        center=_Center(),
        selected_task_id=None,
        api=SimpleNamespace(),
        artifacts_root="artifacts",
    )

    assert calls == ["left", "right"]
    assert st.columns_args and st.columns_args[-1] == [2, 3]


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
