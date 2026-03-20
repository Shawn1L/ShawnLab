from __future__ import annotations

import base64
from datetime import UTC, datetime
from io import BytesIO
from typing import Any

from qfrf.panel.presentation import format_metric_value


_FALLBACK_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+XWn0AAAAASUVORK5CYII="
)


def _safe_float(v: Any) -> float | None:
    try:
        return float(v)
    except Exception:
        return None


def _fmt_metric(v: Any) -> str:
    return str(format_metric_value("auto", v))


def build_single_factor_markdown(record: dict[str, Any]) -> str:
    metrics = record.get("summary_metrics", {})
    if not isinstance(metrics, dict):
        metrics = {}
    now_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "# Single Factor Research Report",
        "",
        f"- exported_at_utc: {now_utc}",
        f"- result_id: {record.get('result_id', '')}",
        f"- factor_name: {record.get('factor_name', '')}",
        f"- label_name: {record.get('label_name', '')}",
        f"- date_range: {record.get('start_date', '')}~{record.get('end_date', '')}",
        f"- generated_at: {record.get('generated_at', '')}",
        "",
        "## Summary Metrics",
        f"- ic_ir: {format_metric_value('ic_ir', metrics.get('ic_ir'))}",
        f"- mean_ic: {format_metric_value('mean_ic', metrics.get('mean_ic'))}",
        f"- spread_ir: {format_metric_value('spread_ir', metrics.get('spread_ir'))}",
        f"- avg_daily_coverage: {format_metric_value('avg_daily_coverage', metrics.get('avg_daily_coverage'))}",
        f"- coverage_days: {format_metric_value('coverage_days', metrics.get('coverage_days'))}",
        f"- valid_days: {format_metric_value('valid_days', metrics.get('valid_days'))}",
    ]
    return "\n".join(lines) + "\n"


def build_single_factor_png(record: dict[str, Any]) -> bytes:
    title = (
        f"{record.get('factor_name', '')} | {record.get('label_name', '')}\n"
        f"{record.get('start_date', '')}~{record.get('end_date', '')}"
    )
    metrics = record.get("summary_metrics", {})
    if not isinstance(metrics, dict):
        metrics = {}
    try:
        import matplotlib.pyplot as plt

        fig = plt.figure(figsize=(8, 4.5), dpi=150)
        ax = fig.add_subplot(111)
        ax.axis("off")
        text_lines = [
            "QFRF Single-Factor Snapshot",
            title,
            f"result_id={record.get('result_id', '')}",
            f"ic_ir={_fmt_metric(metrics.get('ic_ir'))}  mean_ic={_fmt_metric(metrics.get('mean_ic'))}",
            f"spread_ir={_fmt_metric(metrics.get('spread_ir'))}  coverage={_fmt_metric(metrics.get('avg_daily_coverage'))}",
            f"generated_at={record.get('generated_at', '')}",
        ]
        ax.text(0.02, 0.98, "\n".join(text_lines), va="top", ha="left", fontsize=10, family="monospace")
        bio = BytesIO()
        fig.tight_layout()
        fig.savefig(bio, format="png")
        plt.close(fig)
        return bio.getvalue()
    except Exception:
        return base64.b64decode(_FALLBACK_PNG_BASE64)


def build_single_factor_pdf(record: dict[str, Any]) -> bytes:
    md = build_single_factor_markdown(record)
    # Keep generation dependency-free. This compact PDF is valid and starts with %PDF.
    body = "\n".join(
        [
            "BT",
            "/F1 11 Tf",
            "72 760 Td",
            "(QFRF Single-Factor Report) Tj",
            "0 -18 Td",
            f"(result_id: {str(record.get('result_id', '')).replace('(', '[').replace(')', ']')}) Tj",
            "0 -18 Td",
            f"(factor: {str(record.get('factor_name', '')).replace('(', '[').replace(')', ']')}) Tj",
            "0 -18 Td",
            f"(label: {str(record.get('label_name', '')).replace('(', '[').replace(')', ']')}) Tj",
            "ET",
        ]
    )
    stream = body.encode("latin-1", errors="ignore")
    objs: list[bytes] = []
    objs.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objs.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objs.append(
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
    )
    objs.append(b"4 0 obj<< /Length " + str(len(stream)).encode("ascii") + b" >>stream\n" + stream + b"\nendstream endobj\n")
    objs.append(b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n")
    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    offsets: list[int] = []
    out = bytearray(header)
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = f"trailer<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    out.extend(trailer)
    # Ensure markdown content is represented via metadata-like suffix for traceability.
    out.extend(b"\n% " + md[:120].encode("ascii", errors="ignore"))
    return bytes(out)


def build_single_factor_export_bundle(record: dict[str, Any]) -> dict[str, bytes]:
    return {
        "markdown": build_single_factor_markdown(record).encode("utf-8"),
        "png": build_single_factor_png(record),
        "pdf": build_single_factor_pdf(record),
    }
