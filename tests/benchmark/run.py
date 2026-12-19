"""Run the task set against a real model and compare configurations.

    PYTHONPATH=src python -m tests.benchmark.run \\
        --model anthropic-max-w/claude-sonnet-5-5 \\
        --base-url http://localhost:18090 \\
        --repetitions 5 --out /tmp/benchmark.jsonl

Needs ``SYMGATEWAY_API_KEY`` in the environment or in a ``.env`` found from
the current directory upwards. It calls a model, so it costs money: nothing
in the test suite runs it.

Every run has a kernel and a shop of its own. Results are appended to
``--out`` as they finish, one JSON object per line; a second invocation with
the same file runs only what is missing, and ``--report-only`` prints the
summary of a file without running anything.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Any

from symbiote.harness.benchmark import (
    BenchmarkResult,
    BenchmarkRunner,
    compare_paired,
    summarize,
)
from tests.benchmark.tasks import TASKS, TASKS_BY_ID, TaskSpec, build_run

_CACHE = {"cache_control": {"type": "ephemeral"}}

# name -> what differs from the kernel as shipped: ``kernel`` goes to
# ``KernelConfig``, ``environment`` to the symbiote's ``EnvironmentConfig``
# and ``provider_options`` to the adapter. The first one changes nothing.
CONDITIONS: dict[str, dict[str, dict[str, Any]]] = {
    "padrao": {},
    "sem-compactacao": {"kernel": {"loop_compaction_rounds": None}},
    # The symbiote's own switch, which the gateway adapter does not read.
    "flag-prompt-caching": {"environment": {"prompt_caching": True}},
    "cache": {"provider_options": _CACHE},
    "cache-sem-compactacao": {
        "provider_options": _CACHE,
        "kernel": {"loop_compaction_rounds": None},
    },
    # Memories, knowledge and the host's context before the user message
    # instead of in the system prompt. Only the ``memoria`` tasks have any.
    "contexto-no-usuario": {"kernel": {"turn_context": "user"}},
}

_RESPONSE_CHARS = 4000


def _api_key() -> str:
    key = os.environ.get("SYMGATEWAY_API_KEY")
    if not key:
        from dotenv import dotenv_values, find_dotenv

        path = find_dotenv(usecwd=True)
        key = (dotenv_values(path).get("SYMGATEWAY_API_KEY") if path else None) or ""
    if not key:
        raise SystemExit("SYMGATEWAY_API_KEY não definida (ambiente ou .env).")
    return key


def _llm(
    args: argparse.Namespace,
    key: str,
    routed: dict[str, int],
    provider_options: dict[str, Any] | None,
) -> Any:
    """The adapter of one run. ``routed`` counts the calls by the model the
    gateway actually served, which is not always the one asked for."""
    from symbiote.adapters.llm.symgateway import SymGatewayLLMAdapter

    def on_routed(route: dict[str, Any]) -> None:
        served = "/".join(str(route[k]) for k in ("provider", "model") if route.get(k))
        if served:
            routed[served] = routed.get(served, 0) + 1

    return SymGatewayLLMAdapter(
        api_key=key,
        model=args.model,
        base_url=args.base_url,
        session_title="Symbiote benchmark",
        timeout=args.timeout,
        on_routed=on_routed,
        provider_options=provider_options,
    )


def _one(
    args: argparse.Namespace, key: str, condition: str, spec: TaskSpec, repetition: int
) -> dict[str, Any]:
    routed: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="symbiote-bench-") as workdir:
        differs = CONDITIONS[condition]
        run = build_run(
            spec,
            Path(workdir),
            _llm(args, key, routed, differs.get("provider_options")),
            environment=differs.get("environment"),
            **differs.get("kernel", {}),
        )
        try:
            result = BenchmarkRunner(run.kernel).run_task(run.symbiote_id, run.task)
            changed = sorted(run.world.changed())
            traces = run.kernel.inspector.list_traces(symbiote_id=run.symbiote_id, limit=1)
        finally:
            run.kernel.shutdown()
    if result.error is not None:
        # The turn did not finish (provider out of quota, network): that is
        # not a result of the task. Nothing is written, so the next
        # invocation runs it again.
        raise RuntimeError(result.error)
    row = asdict(result)
    row["response"] = row["response"][:_RESPONSE_CHARS]
    row.update(
        condition=condition,
        category=spec.category,
        repetition=repetition,
        model=args.model,
        served=routed,
        world_changed=changed,
        # The calls of the turn, to read why a run failed.
        steps=[
            {
                k: step.get(k)
                for k in (
                    "iteration", "tool_id", "params", "success", "error",
                    "result_chars", "result_hash",
                )
            }
            for step in (traces[0].get("steps") or [] if traces else [])
        ],
    )
    return row


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _results(rows: list[dict[str, Any]]) -> list[BenchmarkResult]:
    return [
        BenchmarkResult(
            task_id=r["task_id"],
            score=r["score"],
            passed=r["passed"],
            iterations=r["iterations"],
        )
        for r in rows
    ]


def report(rows: list[dict[str, Any]], conditions: list[str]) -> str:
    """The summary of a results file, as text."""
    lines: list[str] = []
    by_condition = {c: [r for r in rows if r["condition"] == c] for c in conditions}

    lines.append("condição            tarefas  execuções  média   IC 95%          aprovadas")
    for condition, items in by_condition.items():
        s = summarize(_results(items))
        lines.append(
            f"{condition:<19} {s.tasks:>7}  {s.runs:>9}  {s.mean:.3f}   "
            f"[{s.ci_low:.3f}, {s.ci_high:.3f}]  {s.pass_rate:.1%}"
        )

    lines.append("")
    lines.append("por categoria (média por tarefa)")
    categories = sorted({r["category"] for r in rows})
    lines.append("categoria    " + "  ".join(f"{c:>16}" for c in conditions))
    for category in categories:
        cells = []
        for condition in conditions:
            items = [r for r in by_condition[condition] if r["category"] == category]
            cells.append(f"{summarize(_results(items)).mean:>16.3f}" if items else " " * 16)
        lines.append(f"{category:<12} " + "  ".join(cells))

    lines.append("")
    lines.append("por tarefa (execuções aprovadas / total)")
    lines.append("tarefa                        " + "  ".join(f"{c:>16}" for c in conditions))
    for spec in TASKS:
        cells = []
        for condition in conditions:
            items = [r for r in by_condition[condition] if r["task_id"] == spec.id]
            passed = sum(1 for r in items if r["passed"])
            cells.append(f"{f'{passed}/{len(items)}':>16}" if items else " " * 16)
        lines.append(f"{spec.id:<29} " + "  ".join(cells))

    for other in conditions[1:]:
        c = compare_paired(_results(by_condition[conditions[0]]), _results(by_condition[other]))
        verdict = "distinguível de zero" if c.distinguishable else "não distinguível de zero"
        lines.append("")
        lines.append(
            f"{other} - {conditions[0]}: {c.difference:+.3f} "
            f"(IC 95% [{c.ci_low:+.3f}, {c.ci_high:+.3f}], {c.tasks} tarefas), {verdict}"
        )

    served: dict[str, int] = defaultdict(int)
    for r in rows:
        for model, calls in (r.get("served") or {}).items():
            served[model] += calls
    lines.append("")
    lines.append(
        "chamadas por modelo servido pelo gateway: "
        + (", ".join(f"{m}={n}" for m, n in sorted(served.items())) or "não informado")
    )
    lines.append("")
    lines.append("uso")
    for condition, items in by_condition.items():
        if not items:
            continue
        tokens = sum(r["total_tokens"] for r in items)
        calls = sum(r["llm_calls"] for r in items)
        seconds = sum(r["elapsed_ms"] for r in items) / 1000
        stops: dict[str, int] = defaultdict(int)
        for r in items:
            stops[r["stop_reason"] or "erro"] += 1
        lines.append(
            f"{condition}: {calls} chamadas ao modelo, {tokens} tokens, "
            f"{seconds:.0f}s somados; paradas: {dict(sorted(stops.items()))}"
        )
        usage = [r["usage"] for r in items if r.get("usage")]
        prompt = sum(u.get("prompt_tokens", 0) for u in usage)
        if prompt:
            read = sum(u.get("cache_read_tokens", 0) for u in usage)
            written = sum(u.get("cache_write_tokens", 0) for u in usage)
            lines.append(
                f"    entrada: {prompt} tokens; lidos do cache: {read} "
                f"({read / prompt:.0%}); gravados no cache: {written} "
                f"({written / prompt:.0%}); saída: "
                f"{sum(u.get('completion_tokens', 0) for u in usage)}"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="anthropic-max-w/claude-sonnet-5-5")
    parser.add_argument("--base-url", default=os.environ.get("SYMGATEWAY_BASE_URL"))
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--conditions", default="padrao,sem-compactacao")
    parser.add_argument("--tasks", default="", help="ids separados por vírgula (padrão: todas)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args(argv)

    conditions = [c for c in args.conditions.split(",") if c]
    unknown = [c for c in conditions if c not in CONDITIONS]
    if unknown:
        parser.error(f"condição desconhecida: {unknown}")
    specs = [TASKS_BY_ID[t] for t in args.tasks.split(",") if t] if args.tasks else TASKS

    rows = _load(args.out)
    if not args.report_only:
        key = _api_key()
        done = {(r["condition"], r["task_id"], r["repetition"]) for r in rows}
        pending = [
            (condition, spec, repetition)
            for repetition in range(1, args.repetitions + 1)
            for spec in specs
            for condition in conditions
            if (condition, spec.id, repetition) not in done
        ]
        print(f"{len(pending)} execuções a fazer, {len(done)} já no arquivo", flush=True)
        lock = threading.Lock()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=args.workers) as pool, args.out.open("a") as out:
            futures = {
                pool.submit(_one, args, key, condition, spec, repetition): (
                    condition,
                    spec.id,
                    repetition,
                )
                for condition, spec, repetition in pending
            }
            for count, future in enumerate(as_completed(futures), 1):
                condition, task_id, repetition = futures[future]
                try:
                    row = future.result()
                except Exception as exc:  # the run itself broke, not the task
                    print(f"  falhou {condition}/{task_id}#{repetition}: {exc}", flush=True)
                    continue
                with lock:
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
                rows.append(row)
                mark = "ok " if row["passed"] else "XX "
                print(
                    f"  [{count}/{len(pending)}] {mark}{condition}/{task_id}#{repetition} "
                    f"nota={row['score']} parada={row['stop_reason']} "
                    f"rodadas={row['iterations']} tokens={row['total_tokens']}"
                    + (f" erro={row['error']}" if row["error"] else ""),
                    flush=True,
                )

    selected = [r for r in rows if r["condition"] in conditions]
    if not selected:
        print("nenhum resultado no arquivo")
        return 1
    print()
    print(report(selected, conditions))
    return 0


if __name__ == "__main__":
    sys.exit(main())
