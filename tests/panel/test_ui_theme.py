from __future__ import annotations

import importlib.util
from pathlib import Path

from qfrf.panel.ui_theme import inject_panel_theme


class _FakeSt:
    def __init__(self):
        self.markdowns: list[str] = []

    def markdown(self, body: str, **kwargs):
        self.markdowns.append(str(body))


def _load_module():
    script_path = Path("scripts/research_panel.py").resolve()
    module_name = "test_research_panel_theme_module"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if hasattr(module, "_TASK_CENTERS"):
        module._TASK_CENTERS.clear()
    return module


def test_ui_theme_injection_contains_workspace_shell_classes():
    st = _FakeSt()
    inject_panel_theme(st_module=st)
    text = "\n".join(st.markdowns)
    assert "panel-workspace-shell" in text
    assert "analysis-context-strip" in text
    assert "analysis-toolbar-strip" in text
    assert "task-management-header-strip" in text
    assert "qfrf-term-help-tooltip" in text
    assert "transition-delay: 0.2s" in text


def test_research_panel_main_calls_theme_injection_and_keeps_two_pages(monkeypatch):
    module = _load_module()
    called = {"theme": 0}

    class _FakeSidebar:
        def text_input(self, label: str, value: str = ""):
            return value

        def button(self, label: str):
            return False

    class _FakeSt:
        def __init__(self):
            self.sidebar = _FakeSidebar()
            self.query_params = {}
            self.session_state = {}
            self.page_options = []
            self.titles = []
            self.captions = []

        def set_page_config(self, **kwargs):
            return None

        def title(self, body: str):
            self.titles.append(str(body))

        def caption(self, body: str):
            self.captions.append(str(body))

        def selectbox(self, label: str, options, index: int = 0):
            self.page_options = list(options)
            return self.page_options[index] if self.page_options else None

    fake_st = _FakeSt()
    monkeypatch.setattr(module, "st", fake_st)
    monkeypatch.setattr(module, "load_factor_result_index", lambda **kwargs: {"stats": {}, "factor_results": []})
    monkeypatch.setattr(module, "_task_center_for_root", lambda artifacts_root: type("C", (), {"tick": lambda self: None, "list_tasks": lambda self: []})())
    monkeypatch.setattr(module, "inject_panel_theme", lambda **kwargs: called.__setitem__("theme", called["theme"] + 1))
    monkeypatch.setattr(module, "render_analysis_page", lambda **kwargs: None)

    module.main()
    assert called["theme"] == 1
    assert fake_st.titles == ["因子看板"]
    assert "V0.1" in fake_st.captions
    assert fake_st.page_options == ["因子分析", "评估任务管理"]
