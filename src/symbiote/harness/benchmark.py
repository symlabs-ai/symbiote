"""BenchmarkRunner — evaluate a symbiote against predefined tasks.

Runs benchmark tasks, grades them automatically and produces aggregate
results. Designed for CI, regression testing, and harness evolution
validation.

Grading strategies:

* ``tool_called`` / ``param_match``: which tools the turn called, and with
  which parameters. They say how the turn went, not whether it worked.
* ``outcome``: a function over what the turn produced (``BenchmarkOutcome``:
  the reply, the tool calls, why the loop stopped). The grader usually closes
  over the state the task's tools changed, so it can check the result itself.
* ``custom``: a function over the loop trace (kept for existing suites).

One run of a task says little: results vary between runs. ``summarize`` and
``compare_paired`` take the results of repeated runs and report a confidence
interval, resampling tasks (not runs), so that two configurations are compared
task by task.
"""

from __future__ import annotations

import contextlib
import logging
import random
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from symbiote.runners.base import LoopStep, LoopTrace

if TYPE_CHECKING:
    from symbiote.core.kernel import SymbioteKernel

logger = logging.getLogger(__name__)

PASS_THRESHOLD = 0.5


# ── Data classes ──────────────────────────────────────────────────────────────


@dataclass
class BenchmarkOutcome:
    """What one run of a task produced, as an ``outcome`` grader sees it."""

    text: str
    stop_reason: str = "end_turn"
    iterations: int = 0
    # The tool calls of the turn, in order (``tool_id``, ``params``,
    # ``success``, ``error``). Empty when the turn called no tool.
    steps: list[LoopStep] = field(default_factory=list)
    session_id: str = ""
    usage: dict[str, int] = field(default_factory=dict)

    def called(self, tool_id: str) -> bool:
        return any(step.tool_id == tool_id for step in self.steps)


@dataclass
class BenchmarkTask:
    """A single benchmark task with automated grading."""

    id: str
    description: str  # What to ask the symbiote
    expected_tools: list[str] = field(default_factory=list)
    expected_params: dict[str, Any] = field(default_factory=dict)
    grading: Literal["tool_called", "param_match", "custom", "outcome"] = "tool_called"
    custom_grader: Callable[..., float] | None = None
    outcome_grader: Callable[[BenchmarkOutcome], float] | None = None
    timeout: float = 60.0


@dataclass
class BenchmarkResult:
    """Result of running one benchmark task."""

    task_id: str
    score: float  # 0.0-1.0
    passed: bool
    iterations: int
    tool_calls_made: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    error: str | None = None
    stop_reason: str | None = None
    response: str = ""
    llm_calls: int = 0
    total_tokens: int = 0
    # Token totals of the turn as the kernel counted them (``TurnUsage``):
    # prompt, completion and what was read from / written to the cache.
    usage: dict[str, int] = field(default_factory=dict)


@dataclass
class BenchmarkSuiteResult:
    """Aggregate results from running a full suite."""

    suite_name: str
    symbiote_id: str
    total_tasks: int
    passed: int
    failed: int
    avg_score: float
    results: list[BenchmarkResult] = field(default_factory=list)
    elapsed_ms: int = 0


@dataclass
class ScoreSummary:
    """Mean score of a set of runs, with a confidence interval over tasks."""

    tasks: int
    runs: int
    mean: float
    ci_low: float
    ci_high: float
    pass_rate: float


@dataclass
class PairedComparison:
    """Two configurations compared on the tasks both ran.

    ``difference`` is ``mean_b - mean_a``. ``distinguishable`` is True when
    the confidence interval of the difference leaves zero out.
    """

    tasks: int
    mean_a: float
    mean_b: float
    difference: float
    ci_low: float
    ci_high: float
    distinguishable: bool


# ── Runner ────────────────────────────────────────────────────────────────────


class BenchmarkRunner:
    """Runs benchmark tasks against a symbiote and grades results."""

    def __init__(self, kernel: SymbioteKernel) -> None:
        self._kernel = kernel

    def run_task(self, symbiote_id: str, task: BenchmarkTask) -> BenchmarkResult:
        """Run a single benchmark task and grade it."""
        start = time.monotonic()
        session_id: str | None = None
        try:
            session = self._kernel.start_session(symbiote_id, goal=task.description)
            session_id = session.id

            turn = self._kernel.turn(session.id, task.description)
            trace = self._trace_of(session.id)
            steps = list(trace.steps) if trace is not None else []
            usage = turn.usage.model_dump()
            outcome = BenchmarkOutcome(
                text=turn.text,
                stop_reason=turn.stop_reason,
                iterations=turn.iterations,
                steps=steps,
                session_id=session.id,
                usage=usage,
            )

            score = float(self._grade(task, trace, outcome))

            return BenchmarkResult(
                task_id=task.id,
                score=score,
                passed=score >= PASS_THRESHOLD,
                iterations=turn.iterations,
                tool_calls_made=[step.tool_id for step in steps],
                elapsed_ms=int((time.monotonic() - start) * 1000),
                stop_reason=turn.stop_reason,
                response=turn.text,
                llm_calls=int(usage.get("llm_calls") or 0),
                total_tokens=int(usage.get("total_tokens") or 0),
                usage=usage,
            )
        except Exception as exc:
            logger.warning("[benchmark] task %s failed: %s", task.id, exc)
            return BenchmarkResult(
                task_id=task.id,
                score=0.0,
                passed=False,
                iterations=0,
                elapsed_ms=int((time.monotonic() - start) * 1000),
                error=str(exc),
            )
        finally:
            if session_id is not None:
                with contextlib.suppress(Exception):
                    self._kernel.close_session(session_id)

    def run_suite(
        self,
        symbiote_id: str,
        tasks: list[BenchmarkTask],
        suite_name: str = "default",
    ) -> BenchmarkSuiteResult:
        """Run all tasks and return aggregate results."""
        start = time.monotonic()
        results: list[BenchmarkResult] = []

        for task in tasks:
            result = self.run_task(symbiote_id, task)
            results.append(result)

        elapsed = int((time.monotonic() - start) * 1000)
        passed = sum(1 for r in results if r.passed)
        scores = [r.score for r in results]
        avg_score = sum(scores) / len(scores) if scores else 0.0

        return BenchmarkSuiteResult(
            suite_name=suite_name,
            symbiote_id=symbiote_id,
            total_tasks=len(results),
            passed=passed,
            failed=len(results) - passed,
            avg_score=round(avg_score, 4),
            results=results,
            elapsed_ms=elapsed,
        )

    def _trace_of(self, session_id: str) -> LoopTrace | None:
        """The loop trace of the session's latest turn, as the kernel stored
        it (None when the turn called no tool)."""
        rows = self._kernel.inspector.list_traces(session_id=session_id, limit=1)
        if not rows:
            return None
        row = rows[0]
        return LoopTrace(
            steps=[LoopStep.model_validate(s) for s in row.get("steps") or []],
            total_iterations=row.get("total_iterations") or 0,
            total_tool_calls=row.get("total_tool_calls") or 0,
            total_elapsed_ms=row.get("total_elapsed_ms") or 0,
            stop_reason=row.get("stop_reason"),
            tool_mode=row.get("tool_mode") or "brief",
        )

    # ── Grading ───────────────────────────────────────────────────────────

    def _grade(
        self,
        task: BenchmarkTask,
        trace: object | None,
        outcome: BenchmarkOutcome | None = None,
    ) -> float:
        """Dispatch grading based on task.grading strategy."""
        if task.grading == "outcome" and task.outcome_grader is not None:
            if outcome is None:
                return 0.0
            try:
                return task.outcome_grader(outcome)
            except Exception as exc:
                logger.warning("[benchmark] outcome grader failed: %s", exc)
                return 0.0

        if task.grading == "custom" and task.custom_grader is not None:
            try:
                return task.custom_grader(trace)
            except Exception as exc:
                logger.warning("[benchmark] custom grader failed: %s", exc)
                return 0.0

        if task.grading == "param_match":
            return self.grade_param_match(
                trace, task.expected_tools, task.expected_params
            )

        # Default: tool_called
        return self.grade_tool_called(trace, task.expected_tools)

    @staticmethod
    def grade_tool_called(trace: object | None, expected_tools: list[str]) -> float:
        """Grade: did the expected tools get called?"""
        if not expected_tools:
            return 1.0
        if trace is None:
            return 0.0
        steps = getattr(trace, "steps", [])
        called = {step.tool_id for step in steps}
        matched = sum(1 for t in expected_tools if t in called)
        return matched / len(expected_tools)

    @staticmethod
    def grade_param_match(
        trace: object | None,
        expected_tools: list[str],
        expected_params: dict[str, Any],
    ) -> float:
        """Grade: were the expected params passed to the expected tools?"""
        if not expected_params:
            return 1.0
        if trace is None:
            return 0.0

        steps = getattr(trace, "steps", [])
        # Collect all params from steps matching expected tools
        actual_params: dict[str, Any] = {}
        for step in steps:
            if not expected_tools or step.tool_id in expected_tools:
                actual_params.update(getattr(step, "params", {}))

        if not actual_params:
            return 0.0

        matched = sum(
            1
            for key, value in expected_params.items()
            if key in actual_params and actual_params[key] == value
        )
        return matched / len(expected_params)


# ── Repeated runs ─────────────────────────────────────────────────────────────


def _task_means(results: Iterable[BenchmarkResult]) -> dict[str, float]:
    by_task: dict[str, list[float]] = defaultdict(list)
    for result in results:
        by_task[result.task_id].append(result.score)
    return {task_id: sum(scores) / len(scores) for task_id, scores in by_task.items()}


def _bootstrap_interval(
    values: list[float], confidence: float, resamples: int, seed: int
) -> tuple[float, float]:
    """Percentile bootstrap interval of the mean of ``values``."""
    if len(values) < 2:
        mean = values[0] if values else 0.0
        return mean, mean
    rng = random.Random(seed)
    size = len(values)
    means = sorted(
        sum(rng.choices(values, k=size)) / size for _ in range(resamples)
    )
    tail = (1.0 - confidence) / 2
    low = means[int(tail * (resamples - 1))]
    high = means[int((1.0 - tail) * (resamples - 1))]
    return low, high


def summarize(
    results: Iterable[BenchmarkResult],
    *,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> ScoreSummary:
    """Mean score of repeated runs with a confidence interval.

    Each task counts once, by the mean of its runs, and the interval comes
    from resampling tasks: repeating a task narrows the estimate of that
    task, not the uncertainty of having picked these tasks.
    """
    results = list(results)
    means = list(_task_means(results).values())
    mean = sum(means) / len(means) if means else 0.0
    low, high = _bootstrap_interval(means, confidence, resamples, seed)
    passed = sum(1 for r in results if r.passed)
    return ScoreSummary(
        tasks=len(means),
        runs=len(results),
        mean=round(mean, 4),
        ci_low=round(low, 4),
        ci_high=round(high, 4),
        pass_rate=round(passed / len(results), 4) if results else 0.0,
    )


def compare_paired(
    results_a: Iterable[BenchmarkResult],
    results_b: Iterable[BenchmarkResult],
    *,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> PairedComparison:
    """Compare two configurations on the tasks both ran, task by task.

    The interval is of the mean per-task difference (``b - a``). Comparing
    two suite averages instead would count the difficulty of each task as
    noise.
    """
    means_a = _task_means(results_a)
    means_b = _task_means(results_b)
    shared = sorted(set(means_a) & set(means_b))
    diffs = [means_b[t] - means_a[t] for t in shared]
    count = len(shared)
    mean_a = sum(means_a[t] for t in shared) / count if count else 0.0
    mean_b = sum(means_b[t] for t in shared) / count if count else 0.0
    difference = sum(diffs) / count if count else 0.0
    low, high = _bootstrap_interval(diffs, confidence, resamples, seed)
    return PairedComparison(
        tasks=count,
        mean_a=round(mean_a, 4),
        mean_b=round(mean_b, 4),
        difference=round(difference, 4),
        ci_low=round(low, 4),
        ci_high=round(high, 4),
        distinguishable=count >= 2 and (low > 0 or high < 0),
    )
