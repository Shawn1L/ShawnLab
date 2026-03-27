from __future__ import annotations

from typing import Any


def inject_panel_theme(*, st_module: Any) -> None:
    css = """
<style>
.panel-workspace-shell {
  background: #f4f7fb;
}
.analysis-context-strip,
.analysis-toolbar-strip,
.task-management-header-strip {
  border: 1px solid #d9e2ef;
  border-radius: 8px;
  padding: 6px 10px;
  background: #ffffff;
}
.workspace-panel {
  border: 1px solid #d9e2ef;
  border-radius: 10px;
  background: #ffffff;
  padding: 10px;
}
</style>
"""
    try:
        st_module.markdown(css, unsafe_allow_html=True)
    except TypeError:
        st_module.markdown(css)
