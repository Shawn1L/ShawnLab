from __future__ import annotations

import hashlib
import math
from typing import Any

import pandas as pd

DEFAULT_FACTOR_SUMMARY_TOP_N = 10
FACTOR_COLOR_SELECTION_MAX = 10

FACTOR_COLOR_POOL = [
    "#1b9e77",
    "#d95f02",
    "#7570b3",
    "#e7298a",
    "#66a61e",
    "#e6ab02",
    "#a6761d",
    "#666666",
    "#1f78b4",
    "#b2df8a",
    "#fb9a99",
    "#fdbf6f",
]

METRIC_FORMAT_RULES: dict[str, str] = {
    "ic_ir": "float4",
    "mean_ic": "float4",
    "spread_ir": "float4",
    "monotonicity_score": "float3",
    "avg_daily_coverage": "pct2",
    "coverage_ratio": "pct2",
    "total_return": "pct2",
    "max_drawdown": "pct2",
    "sharpe": "float3",
    "valid_days": "int",
    "coverage_days": "int",
    "trade_count": "int",
    "n_quantiles": "int",
    "k": "int",
}

SORT_BY_DISPLAY_MAP: dict[str, str] = {
    "ic_ir": "IC IR",
    "mean_ic": "Mean IC",
    "spread_ir": "Spread IR",
    "monotonicity_score": "Monotonicity Score",
    "avg_daily_coverage": "Avg Coverage",
}

TERM_GLOSSARY: dict[str, str] = {
    "因子": "用于排序或打分股票的特征值。",
    "标签": "用于评估因子有效性的目标变量（如未来收益）。",
    "分组数": "按因子值切分的分位组数量。",
    "IC": "因子值与未来收益的截面相关系数。",
    "Rank IC": "基于秩相关的 IC，更稳健地反映单调关系。",
    "IC IR": "IC 的均值/标准差，反映稳定性。通常 >0.30 可视为较稳健，0.10~0.30 为一般，<0.10 偏弱；若为负值，通常说明方向可能失效或不稳定。",
    "Mean IC": "样本期内 IC 的平均值，反映因子平均预测方向。绝对值越大越好；接近 0 说明预测能力弱，若长期为负通常要检查排序方向或因子定义。",
    "Rolling IC": "滚动窗口下的 IC 均值变化，用于看稳定性是否随时间漂移。长期稳定在 0 上方更理想；频繁穿越 0 或波动很大，通常说明稳定性不足。",
    "Spread": "高分组与低分组收益差。",
    "Spread IR": "Spread 的均值/标准差，衡量多空分组收益差的稳定性。通常 >0.30 较好，0.10~0.30 一般，<0.10 偏弱；若长期为负，通常说明分组排序方向存在问题。",
    "Quantile": "按因子排序后分位桶。",
    "Quantile Returns": "各分位组的收益序列。",
    "Monotonicity Score": "分位收益随分位变化的单调程度评分。",
    "Coverage": "有效样本覆盖率，越高说明可参与评估的样本越完整。通常 >80% 较理想，50%~80% 需结合业务判断，过低会显著削弱结果可信度。",
    "Valid Days": "满足评估条件的有效交易日数量。",
    "Factor Distribution": "因子值在样本中的分布特征。",
    "IC Histogram": "IC 的频次分布图。",
    "NaN Coverage": "缺失值覆盖统计，用于识别数据可用性风险。",
    "因子相关性矩阵": "因子间相关关系矩阵。",
    "Preprocessing Hash": "预处理参数快照哈希，用于上下文一致性校验。",
    "Group Key": "同一研究上下文的聚合键。",
    "TopK": "按因子排序选前 K 个标的。",
    "调仓频率": "组合再平衡的时间频率。",
    "单仓上限": "单只标的最大权重约束。",
    "排序方向": "因子高分优先或低分优先。",
    "总收益": "回测区间累计收益率。",
    "最大回撤": "净值从峰值到谷值的最大跌幅。",
    "Sharpe": "Sharpe Ratio = (Rp - Rf) / sigma_p，用于风险调整后收益评估。",
    "回测联动": "由研究结果直接触发并对齐上下文的回测流程。",
    "Research Session": "组织任务、参数快照与结果的研究会话。",
    "参数快照": "某次操作时使用的参数记录。",
    "任务快照": "任务状态、参数与产物路径的记录。",
    "批量评估任务": "对一组因子执行统一参数评估的任务。",
    "Coverage 任务": "生成 NaN/覆盖率报告的任务。",
}


def factor_color(factor_name: str) -> str:
    key = str(factor_name or "")
    if not key:
        return FACTOR_COLOR_POOL[0]
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(FACTOR_COLOR_POOL)
    return FACTOR_COLOR_POOL[idx]


def build_factor_color_map(factor_names: list[str]) -> dict[str, str]:
    return {str(f): factor_color(str(f)) for f in factor_names if str(f)}


def sort_by_display_name(sort_by: str) -> str:
    return SORT_BY_DISPLAY_MAP.get(str(sort_by), str(sort_by))


def resolve_color_scope(
    *,
    selected_factors: list[str],
    displayed_factors: list[str],
    max_size: int = FACTOR_COLOR_SELECTION_MAX,
) -> tuple[list[str], str | None]:
    scope = [str(x) for x in (selected_factors or displayed_factors) if str(x)]
    seen: set[str] = set()
    deduped: list[str] = []
    for f in scope:
        if f in seen:
            continue
        seen.add(f)
        deduped.append(f)
    limit = max(1, int(max_size))
    if len(deduped) > limit:
        return deduped[:limit], f"当前选择因子数量为 {len(deduped)}，最多支持 {limit} 个颜色映射，请先缩减选择范围。"
    return deduped, None


def _to_float(v: Any) -> float | None:
    try:
        return float(v)
    except Exception:
        return None


def format_metric_value(metric_name: str, value: Any) -> Any:
    if value is None:
        return ""
    rule = METRIC_FORMAT_RULES.get(str(metric_name), "auto")
    if rule == "int":
        fv = _to_float(value)
        if fv is None or (not math.isfinite(fv)):
            return ""
        return str(int(round(fv)))
    if rule == "pct2":
        fv = _to_float(value)
        if fv is None or (not math.isfinite(fv)):
            return ""
        return f"{fv * 100:.2f}%"
    if rule == "float4":
        fv = _to_float(value)
        if fv is None or (not math.isfinite(fv)):
            return ""
        return f"{fv:.4f}"
    if rule == "float3":
        fv = _to_float(value)
        if fv is None or (not math.isfinite(fv)):
            return ""
        return f"{fv:.3f}"
    fv = _to_float(value)
    if fv is not None and (not math.isfinite(fv)):
        return ""
    if fv is None:
        return value
    return f"{fv:.4f}"


def format_dataframe_for_display(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    out = df.copy()
    for col in out.columns:
        if str(col) in {"start_date", "end_date", "generated_at", "trade_date", "result_id", "summary_path"}:
            continue
        if out[col].dtype == object or pd.api.types.is_numeric_dtype(out[col]):
            out[col] = out[col].map(lambda x: format_metric_value(str(col), x))
    return out


def term_with_help(label: str, term_key: str) -> str:
    tip = TERM_GLOSSARY.get(term_key, "")
    if not tip:
        return label
    safe_tip = (
        tip.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return (
        f"<span class=\"qfrf-term-label\">{label}</span>"
        f"<span class=\"qfrf-term-help\" tabindex=\"0\">"
        f"<span class=\"qfrf-term-help-icon\">?</span>"
        f"<span class=\"qfrf-term-help-tooltip\">{safe_tip}</span>"
        f"</span>"
    )


def render_html_markdown(st_module: Any, body: str) -> None:
    try:
        st_module.markdown(body, unsafe_allow_html=True)
    except TypeError:
        st_module.markdown(body)


def build_term_catalog_markdown(term_keys: list[str]) -> str:
    uniq = []
    seen: set[str] = set()
    for k in term_keys:
        key = str(k)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(key)
    lines = ["### 术语说明（统一入口）", ""]
    for key in uniq:
        desc = TERM_GLOSSARY.get(key, "")
        if desc:
            lines.append(f"- **{key}**: {desc}")
    return "\n".join(lines) + "\n"
