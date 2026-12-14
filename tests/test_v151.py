"""1.5.1: a tool result too large to log whole keeps a digest.

A week of Anchorage GIS logs (December 2026) had 95 of 439 tool results
logged as `{"_truncated": true, "_bytes": ..., "_keys": [...]}` and
nothing else, so a review could not tell what those calls had answered.
"""

import json

import pytest

from core.logging_utils import (
    LOG_TEXT_HEAD_CHARS,
    cap_for_log,
    format_jsonrpc_response_log,
    set_log_value_limit,
)


@pytest.fixture(autouse=True)
def default_limit():
    set_log_value_limit(None)
    yield
    set_log_value_limit(None)


def _big_result(**structured):
    return {
        "content": [{"type": "text", "text": "Returned 900 rows. " + "r" * 50_000}],
        "structuredContent": {"rows": ["r" * 50_000], **structured},
        "isError": False,
    }


def test_a_capped_result_keeps_its_summary_caveat_codes_and_text_head():
    result = _big_result(
        summary={"returned": 900, "total_count": 4715, "truncated": True},
        caveats=[
            {"code": "result_truncated", "message": "m" * 2_000},
            {"code": "other_layers", "message": "x"},
            {"message": "no code"},
            "not a dict",
        ],
    )
    logged = format_jsonrpc_response_log(7, "tools/call", result=result)[
        "jsonrpc_result"
    ]
    assert logged["_truncated"] is True
    assert logged["isError"] is False
    assert logged["_summary"] == {
        "returned": 900, "total_count": 4715, "truncated": True,
    }
    assert logged["_caveat_codes"] == ["result_truncated", "other_layers"]
    assert logged["_text_head"].startswith("Returned 900 rows. ")
    assert len(logged["_text_head"]) == LOG_TEXT_HEAD_CHARS
    assert logged["_text_chars"] > 50_000
    # Still a small line.
    assert len(json.dumps(logged)) < 1_500


def test_a_large_summary_is_left_out():
    result = _big_result(summary={"blob": "s" * 5_000})
    logged = cap_for_log(result)
    assert "_summary" not in logged
    assert "_caveat_codes" not in logged


def test_a_result_without_structured_content_keeps_the_text_head():
    logged = cap_for_log(
        {"content": [{"type": "image"}, {"type": "text", "text": "t" * 20_000}]}
    )
    assert logged["_text_head"] == "t" * LOG_TEXT_HEAD_CHARS
    assert "_summary" not in logged


def test_odd_shapes_do_not_raise():
    for value in (
        {"content": "x" * 20_000},
        {"content": [None, 3, {"text": 5}], "pad": "x" * 20_000},
        {"structuredContent": ["x" * 20_000]},
        {"structuredContent": {"summary": "s", "caveats": {"a": 1}}, "pad": "x" * 20_000},
    ):
        logged = cap_for_log(value)
        assert logged["_truncated"] is True
        assert "_summary" not in logged


def test_a_small_result_is_still_logged_whole():
    result = {"content": [{"type": "text", "text": "ok"}], "isError": False}
    assert cap_for_log(result) is result
