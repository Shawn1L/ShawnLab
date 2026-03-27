from __future__ import annotations

import pandas as pd

from qfrf.panel.components.result_stream import build_result_stream_view, normalize_compare_queue


def test_result_stream_marks_selected_and_compare_queued_rows() -> None:
    table = pd.DataFrame(
        [
            {"result_id": "r1", "factor_name": "ret_10"},
            {"result_id": "r2", "factor_name": "ret_20"},
            {"result_id": "r3", "factor_name": "ret_30"},
        ]
    )
    out = build_result_stream_view(
        table_df=table,
        selected_result_id="r2",
        compare_queue_ids=["r1", "r3"],
    )
    states = {str(r["result_id"]): str(r["row_state"]) for r in out.to_dict(orient="records")}
    assert states["r2"] == "selected"
    assert states["r1"] == "compare-queued"
    assert states["r3"] == "compare-queued"


def test_compare_queue_normalization_caps_to_six() -> None:
    effective, truncated = normalize_compare_queue(
        compare_queue_ids=["r1", "r2", "r3", "r4", "r5", "r6", "r7"],
        available_result_ids=["r1", "r2", "r3", "r4", "r5", "r6", "r7", "r8"],
        max_size=6,
    )
    assert effective == ["r1", "r2", "r3", "r4", "r5", "r6"]
    assert truncated is True
