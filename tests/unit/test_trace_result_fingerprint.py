"""The trace says how much each tool call returned and whether two calls
returned the same thing, without keeping the content."""

from __future__ import annotations

import json
from pathlib import Path

from symbiote.agent_protocols.base import tool_result_fingerprint
from symbiote.environment.descriptors import ToolCallResult
from symbiote.runners.base import LoopStep
from tests.support import ScriptedLLM, add_tool, make_kernel, tool_call_block


def _result(output=None, *, success: bool = True, error: str | None = None) -> ToolCallResult:
    return ToolCallResult(tool_id="t", success=success, output=output, error=error)


def test_size_is_the_whole_result_as_the_model_would_read_it() -> None:
    output = {"nome": "café", "itens": list(range(50))}

    chars, digest = tool_result_fingerprint(_result(output))

    assert chars == len(json.dumps(output, ensure_ascii=False))
    assert len(digest) == 16


def test_equal_results_have_the_same_hash_and_different_ones_do_not() -> None:
    first = tool_result_fingerprint(_result({"a": 1}))

    assert tool_result_fingerprint(_result({"a": 1})) == first
    assert tool_result_fingerprint(_result({"a": 2}))[1] != first[1]


def test_a_failed_call_is_measured_by_its_error() -> None:
    chars, digest = tool_result_fingerprint(_result(success=False, error="boom"))

    assert chars == 4
    assert digest != tool_result_fingerprint(_result("boom"))[1]


def test_a_step_written_before_the_fields_existed_still_loads() -> None:
    step = LoopStep(**{"iteration": 1, "tool_id": "t", "params": {}, "success": True})

    assert step.result_chars is None
    assert step.result_hash is None


def test_stored_trace_tells_a_reread_from_a_new_observation(tmp_path: Path) -> None:
    script = [
        tool_call_block("doc", id=1),
        tool_call_block("clock", n=1),
        tool_call_block("doc", id=1),
        tool_call_block("clock", n=2),
        "pronto",
    ]
    ticks = iter(range(100))
    kernel = make_kernel(tmp_path, ScriptedLLM(lambda i, messages: script[i]))
    sym = kernel.create_symbiote(name="a", role="assistant")
    add_tool(kernel, sym.id, "doc", lambda p: "o mesmo texto " * 40)
    add_tool(kernel, sym.id, "clock", lambda p: f"tick {next(ticks)}")
    session = kernel.start_session(sym.id)

    kernel.message(session.id, "leia")

    steps = kernel.inspector.list_traces(session_id=session.id, limit=1)[0]["steps"]
    doc_1, clock_1, doc_2, clock_2 = steps
    assert doc_1["result_hash"] == doc_2["result_hash"]
    assert clock_1["result_hash"] != clock_2["result_hash"]
    assert doc_1["result_chars"] == len(json.dumps("o mesmo texto " * 40))
    assert "o mesmo texto" not in json.dumps(steps)
    kernel.shutdown()
