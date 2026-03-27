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
.qfrf-term-help {
  position: relative;
  display: inline-flex;
  align-items: center;
  margin-left: 4px;
  vertical-align: middle;
}
.qfrf-term-help-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #98a2b3;
  color: #ffffff;
  font-size: 10px;
  font-weight: 700;
  line-height: 14px;
}
.qfrf-term-help-tooltip {
  position: absolute;
  left: 20px;
  top: 50%;
  transform: translateY(-50%);
  min-width: 180px;
  max-width: 280px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #273142;
  color: #ffffff;
  font-size: 12px;
  line-height: 1.45;
  white-space: normal;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.18);
  opacity: 0;
  visibility: hidden;
  transition: opacity 0.18s ease, visibility 0.18s ease;
  transition-delay: 0.2s;
  z-index: 50;
}
.qfrf-term-help:hover .qfrf-term-help-tooltip,
.qfrf-term-help:focus-within .qfrf-term-help-tooltip {
  opacity: 1;
  visibility: visible;
}
</style>
"""
    try:
        st_module.markdown(css, unsafe_allow_html=True)
    except TypeError:
        st_module.markdown(css)
