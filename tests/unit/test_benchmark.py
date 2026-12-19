"""Tests for H-11: BenchmarkRunner — task grading and suite aggregation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pytest

from symbiote.core.turn_result import TurnOutcome
from symbiote.harness.benchmark import (
    BenchmarkOutcome,
    BenchmarkResult,
    BenchmarkRunner,
    BenchmarkSuiteResult,
    BenchmarkTask,
    compare_paired,
    summarize,
)
from tests.support import ScriptedLLM, add_tool, make_kernel, tool_call_block

# ── Fake trace objects ────────────────────────────────────────────────────────


@dataclass
class FakeStep:
    tool_id: str
    params: dict[str, Any] = field(default_factory=dict)
    iteration: int = 1
    success: bool = True
    error: str | None = None
    elapsed_ms: int = 10


@dataclass
class FakeTrace:
    steps: list[FakeStep] = field(default_factory=list)
    total_iterations: int = 0
    total_tool_calls: int = 0
    total_elapsed_ms: int = 0
    stop_reason: str | None = None


@dataclass
class FakeSession:
    id: str = "sess-1"


class FakeKernel:
    """Minimal kernel mock: ``turn()`` and the trace the inspector returns."""

    def __init__(self, trace: FakeTrace | None = None) -> None:
        self._trace = trace
        self.inspector = self

    def start_session(self, symbiote_id: str, goal: str | None = None) -> FakeSession:
        return FakeSession()

    def turn(self, session_id: str, content: str) -> TurnOutcome:
        trace = self._trace
        if trace is None:
            return TurnOutcome(text="OK")
        return TurnOutcome(
            text="OK",
            iterations=trace.total_iterations,
            stop_reason=trace.stop_reason or "end_turn",
        )

    def list_traces(self, *, session_id: str, limit: int = 50) -> list[dict]:
        trace = self._trace
        if trace is None:
            return []
        return [
            {
                "steps": [asdict(step) for step in trace.steps],
                "total_iterations": trace.total_iterations,
                "total_tool_calls": trace.total_tool_calls,
                "total_elapsed_ms": trace.total_elapsed_ms,
                "stop_reason": trace.stop_reason,
            }
        ]

    def close_session(self, session_id: str) -> None:
        pass


# ── BenchmarkTask creation ────────────────────────────────────────────────────


class TestBenchmarkTaskDefaults:
    def test_defaults(self) -> None:
        task = BenchmarkTask(id="t1", description="Do something")
        assert task.expected_tools == []
        assert task.expected_params == {}
        assert task.grading == "tool_called"
        assert task.custom_grader is None
        assert task.timeout == 60.0

    def test_custom_values(self) -> None:
        task = BenchmarkTask(
            id="t2",
            description="Use tool X",
            expected_tools=["tool_x"],
            expected_params={"key": "val"},
            grading="param_match",
            timeout=30.0,
        )
        assert task.expected_tools == ["tool_x"]
        assert task.grading == "param_match"


# ── grade_tool_called ─────────────────────────────────────────────────────────


class TestGradeToolCalled:
    def test_correct_tools_score_1(self) -> None:
        trace = FakeTrace(steps=[FakeStep(tool_id="search"), FakeStep(tool_id="save")])
        score = BenchmarkRunner.grade_tool_called(trace, ["search", "save"])
        assert score == 1.0

    def test_missing_tools_score_0(self) -> None:
        trace = FakeTrace(steps=[FakeStep(tool_id="unrelated")])
        score = BenchmarkRunner.grade_tool_called(trace, ["search", "save"])
        assert score == 0.0

    def test_partial_match(self) -> None:
        trace = FakeTrace(steps=[FakeStep(tool_id="search")])
        score = BenchmarkRunner.grade_tool_called(trace, ["search", "save"])
        assert score == 0.5

    def test_no_expected_tools_score_1(self) -> None:
        trace = FakeTrace(steps=[FakeStep(tool_id="anything")])
        score = BenchmarkRunner.grade_tool_called(trace, [])
        assert score == 1.0

    def test_none_trace_score_0(self) -> None:
        score = BenchmarkRunner.grade_tool_called(None, ["search"])
        assert score == 0.0


# ── grade_param_match ─────────────────────────────────────────────────────────


class TestGradeParamMatch:
    def test_correct_params_score_1(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="search", params={"query": "hello", "limit": 10})]
        )
        score = BenchmarkRunner.grade_param_match(
            trace, ["search"], {"query": "hello", "limit": 10}
        )
        assert score == 1.0

    def test_partial_params(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="search", params={"query": "hello"})]
        )
        score = BenchmarkRunner.grade_param_match(
            trace, ["search"], {"query": "hello", "limit": 10}
        )
        assert score == 0.5

    def test_no_params_expected_score_1(self) -> None:
        trace = FakeTrace(steps=[FakeStep(tool_id="search")])
        score = BenchmarkRunner.grade_param_match(trace, ["search"], {})
        assert score == 1.0

    def test_none_trace_score_0(self) -> None:
        score = BenchmarkRunner.grade_param_match(None, ["search"], {"query": "x"})
        assert score == 0.0

    def test_wrong_tool_no_match(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="unrelated", params={"query": "hello"})]
        )
        score = BenchmarkRunner.grade_param_match(
            trace, ["search"], {"query": "hello"}
        )
        assert score == 0.0


# ── run_task ──────────────────────────────────────────────────────────────────


class TestRunTask:
    def test_task_passes_when_correct_tools(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="search")],
            total_iterations=1,
        )
        kernel = FakeKernel(trace=trace)
        runner = BenchmarkRunner(kernel)
        task = BenchmarkTask(id="t1", description="Search", expected_tools=["search"])

        result = runner.run_task("sym-1", task)

        assert result.passed is True
        assert result.score == 1.0
        assert result.tool_calls_made == ["search"]
        assert result.iterations == 1
        assert result.error is None

    def test_task_fails_when_wrong_tools(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="wrong_tool")],
            total_iterations=1,
        )
        kernel = FakeKernel(trace=trace)
        runner = BenchmarkRunner(kernel)
        task = BenchmarkTask(id="t2", description="Search", expected_tools=["search"])

        result = runner.run_task("sym-1", task)

        assert result.passed is False
        assert result.score == 0.0
        assert result.tool_calls_made == ["wrong_tool"]

    def test_task_with_custom_grader(self) -> None:
        trace = FakeTrace(steps=[], total_iterations=0)
        kernel = FakeKernel(trace=trace)
        runner = BenchmarkRunner(kernel)

        def custom(t: object) -> float:
            return 0.75

        task = BenchmarkTask(
            id="t3", description="Custom", grading="custom", custom_grader=custom
        )
        result = runner.run_task("sym-1", task)

        assert result.score == 0.75
        assert result.passed is True

    def test_task_error_returns_zero(self) -> None:
        class BrokenKernel:
            def start_session(self, *a, **kw):
                raise RuntimeError("boom")

        runner = BenchmarkRunner(BrokenKernel())
        task = BenchmarkTask(id="t4", description="Fail", expected_tools=["x"])

        result = runner.run_task("sym-1", task)
        assert result.passed is False
        assert result.score == 0.0
        assert result.error is not None


# ── run_suite ─────────────────────────────────────────────────────────────────


class TestRunSuite:
    def test_suite_aggregation(self) -> None:
        trace = FakeTrace(
            steps=[FakeStep(tool_id="search")],
            total_iterations=1,
        )
        kernel = FakeKernel(trace=trace)
        runner = BenchmarkRunner(kernel)

        tasks = [
            BenchmarkTask(id="t1", description="Search", expected_tools=["search"]),
            BenchmarkTask(id="t2", description="Save", expected_tools=["save"]),
        ]

        suite = runner.run_suite("sym-1", tasks, suite_name="regression")

        assert suite.suite_name == "regression"
        assert suite.symbiote_id == "sym-1"
        assert suite.total_tasks == 2
        assert suite.passed == 1  # t1 passes (search), t2 fails (save not called)
        assert suite.failed == 1
        assert suite.avg_score == 0.5
        assert len(suite.results) == 2
        assert suite.elapsed_ms >= 0


class TestBenchmarkSuiteResultStructure:
    def test_fields_present(self) -> None:
        result = BenchmarkSuiteResult(
            suite_name="test",
            symbiote_id="sym-1",
            total_tasks=3,
            passed=2,
            failed=1,
            avg_score=0.667,
            results=[],
            elapsed_ms=100,
        )
        assert result.suite_name == "test"
        assert result.total_tasks == 3
        assert result.passed == 2
        assert result.failed == 1
        assert result.avg_score == 0.667
        assert result.elapsed_ms == 100


# ── A real kernel ─────────────────────────────────────────────────────────────


def _kernel_with_tool(tmp_path: Path, reply: str):
    """A kernel whose model calls ``save`` once and then answers ``reply``."""
    saved: list[dict] = []
    llm = ScriptedLLM(
        lambda i, _m: tool_call_block("save", value=7) if i == 0 else reply
    )
    kernel = make_kernel(tmp_path, llm)
    symbiote = kernel.create_symbiote(name="a", role="assistant")
    add_tool(kernel, symbiote.id, "save", lambda p: saved.append(p) or "saved")
    return kernel, symbiote.id, saved


class TestRealKernel:
    """The runner reads the turn from the kernel's own API. It used to read
    ``kernel._last_trace``, which the kernel no longer has, so every
    ``tool_called`` task scored zero against a real kernel."""

    def test_tool_called_sees_the_tools_of_the_turn(self, tmp_path: Path) -> None:
        kernel, symbiote_id, _saved = _kernel_with_tool(tmp_path, "done")
        try:
            task = BenchmarkTask(id="t", description="save 7", expected_tools=["save"])
            result = BenchmarkRunner(kernel).run_task(symbiote_id, task)
        finally:
            kernel.shutdown()

        assert result.error is None
        assert result.tool_calls_made == ["save"]
        assert result.score == 1.0
        assert result.stop_reason == "end_turn"
        assert result.response == "done"
        assert result.usage["llm_calls"] == 2

    def test_outcome_grader_reads_reply_and_changed_state(self, tmp_path: Path) -> None:
        kernel, symbiote_id, saved = _kernel_with_tool(tmp_path, "saved 7")
        seen: list[BenchmarkOutcome] = []

        def grader(outcome: BenchmarkOutcome) -> float:
            seen.append(outcome)
            return 1.0 if saved == [{"value": 7}] and "7" in outcome.text else 0.0

        try:
            task = BenchmarkTask(
                id="t", description="save 7", grading="outcome", outcome_grader=grader
            )
            result = BenchmarkRunner(kernel).run_task(symbiote_id, task)
        finally:
            kernel.shutdown()

        assert result.score == 1.0
        assert seen[0].called("save")
        assert seen[0].steps[0].params == {"value": 7}
        assert seen[0].usage["llm_calls"] == 2

    def test_outcome_grader_that_raises_scores_zero(self, tmp_path: Path) -> None:
        kernel, symbiote_id, _saved = _kernel_with_tool(tmp_path, "done")

        def grader(outcome: BenchmarkOutcome) -> float:
            raise RuntimeError("bad grader")

        try:
            task = BenchmarkTask(
                id="t", description="x", grading="outcome", outcome_grader=grader
            )
            result = BenchmarkRunner(kernel).run_task(symbiote_id, task)
        finally:
            kernel.shutdown()

        assert result.score == 0.0
        assert result.passed is False


# ── Repeated runs ─────────────────────────────────────────────────────────────


def _runs(scores: dict[str, list[float]]) -> list[BenchmarkResult]:
    return [
        BenchmarkResult(task_id=task, score=s, passed=s >= 0.5, iterations=1)
        for task, values in scores.items()
        for s in values
    ]


class TestSummarize:
    def test_each_task_counts_once(self) -> None:
        # Ten runs of an easy task and one of a hard one: the mean is of the
        # two tasks, not of the eleven runs.
        summary = summarize(_runs({"easy": [1.0] * 10, "hard": [0.0]}))
        assert summary.tasks == 2
        assert summary.runs == 11
        assert summary.mean == 0.5
        assert summary.pass_rate == round(10 / 11, 4)

    def test_interval_contains_the_mean_and_is_reproducible(self) -> None:
        runs = _runs({f"t{i}": [1.0 if i % 3 else 0.0] * 2 for i in range(12)})
        first, second = summarize(runs), summarize(runs)
        assert first == second
        assert first.ci_low <= first.mean <= first.ci_high
        assert first.ci_low < first.ci_high

    def test_empty(self) -> None:
        summary = summarize([])
        assert (summary.tasks, summary.runs, summary.mean) == (0, 0, 0.0)


class TestComparePaired:
    def test_consistent_gain_is_distinguishable(self) -> None:
        a = _runs({f"t{i}": [0.0, 0.5] for i in range(10)})
        b = _runs({f"t{i}": [1.0, 1.0] for i in range(10)})
        result = compare_paired(a, b)
        assert result.tasks == 10
        assert result.difference == 0.75
        assert result.ci_low > 0
        assert result.distinguishable is True

    def test_mixed_differences_are_not(self) -> None:
        a = _runs({f"t{i}": [1.0 if i % 2 else 0.0] for i in range(10)})
        b = _runs({f"t{i}": [0.0 if i % 2 else 1.0] for i in range(10)})
        result = compare_paired(a, b)
        assert result.difference == 0.0
        assert result.distinguishable is False

    def test_only_shared_tasks_are_compared(self) -> None:
        a = _runs({"both": [0.0], "only_a": [1.0]})
        b = _runs({"both": [1.0], "only_b": [0.0]})
        result = compare_paired(a, b)
        assert result.tasks == 1
        assert (result.mean_a, result.mean_b, result.difference) == (0.0, 1.0, 1.0)
