from __future__ import annotations

import pandas as pd

from qfrf.panel.presentation import (
    FACTOR_COLOR_SELECTION_MAX,
    build_term_catalog_markdown,
    build_factor_color_map,
    factor_color,
    format_dataframe_for_display,
    format_metric_value,
    resolve_color_scope,
    sort_by_display_name,
    term_with_help,
)


def test_factor_color_is_stable_for_same_factor():
    c1 = factor_color("ret_20")
    c2 = factor_color("ret_20")
    assert c1 == c2
    mapping = build_factor_color_map(["ret_20", "ret_10"])
    assert mapping["ret_20"] == c1


def test_metric_formatting_rules():
    assert format_metric_value("ic_ir", 0.123456) == "0.1235"
    assert format_metric_value("avg_daily_coverage", 0.91234) == "91.23%"
    assert format_metric_value("valid_days", 18.2) == "18"
    assert format_metric_value("valid_days", float("nan")) == ""
    assert format_metric_value("trade_count", float("nan")) == ""


def test_format_dataframe_for_display():
    df = pd.DataFrame(
        [
            {
                "factor_name": "ret_20",
                "ic_ir": 0.123456,
                "avg_daily_coverage": 0.9,
                "valid_days": 18,
                "generated_at": "2026-03-20T00:00:00Z",
            }
        ]
    )
    out = format_dataframe_for_display(df)
    assert out.loc[0, "ic_ir"] == "0.1235"
    assert out.loc[0, "avg_daily_coverage"] == "90.00%"
    assert out.loc[0, "valid_days"] == "18"
    assert out.loc[0, "generated_at"] == "2026-03-20T00:00:00Z"


def test_term_with_help_contains_hover_mark():
    text = term_with_help("IC IR", "IC IR")
    assert "qfrf-term-help-icon" in text
    assert "qfrf-term-help-tooltip" in text
    assert "IC 的均值/标准差" in text
    assert "0.10~0.30" in text


def test_resolve_color_scope_warns_when_exceeds_limit():
    selected = [f"f{i}" for i in range(FACTOR_COLOR_SELECTION_MAX + 2)]
    scope, warn = resolve_color_scope(selected_factors=selected, displayed_factors=[], max_size=FACTOR_COLOR_SELECTION_MAX)
    assert len(scope) == FACTOR_COLOR_SELECTION_MAX
    assert warn is not None and "最多支持" in warn


def test_build_term_catalog_markdown_contains_sharpe_formula():
    md = build_term_catalog_markdown(["Sharpe", "IC"])
    assert "Sharpe Ratio" in md


def test_sort_by_display_name_mapping():
    assert sort_by_display_name("ic_ir") == "IC IR"
    assert sort_by_display_name("avg_daily_coverage") == "Avg Coverage"
