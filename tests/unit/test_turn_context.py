"""``KernelConfig(turn_context="user")``: what changes from turn to turn (the
host's context, memories, knowledge) leaves the system prompt, which is then
the same in every turn and session of a symbiote."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as ConfigError

from symbiote.core.exceptions import ValidationError
from symbiote.core.models import MemoryEntry
from symbiote.runners.chat import ChatRunner
from tests.support import ScriptedLLM, make_kernel

OPEN = "[Turn Context — supplied by the system for this turn, not written by the user]"
CLOSE = "[/Turn Context]"
REFUND = "Zeca prefere reembolso em credito da loja"
SHIPPING = "Bia pede entrega expressa em todo pedido"


def _setup(tmp_path: Path, **config):
    seen: list[list[dict]] = []

    def fn(i: int, messages: list[dict]) -> str:
        seen.append([dict(m) for m in messages])
        return "ok"

    kernel = make_kernel(tmp_path, ScriptedLLM(fn), runtime_context="off", **config)
    sym = kernel.create_symbiote(name="a", role="assistant")
    for content in (REFUND, SHIPPING):
        kernel.memory.store(
            MemoryEntry(
                symbiote_id=sym.id, type="preference", scope="global",
                content=content, source="user",
            )
        )
    return kernel, sym, seen


def _ask(kernel, sym, text: str, **kw) -> str:
    session = kernel.start_session(sym.id)
    kernel.message(session.id, text, **kw)
    return session.id


def test_by_default_the_turns_context_is_in_the_system_prompt(tmp_path: Path) -> None:
    kernel, sym, seen = _setup(tmp_path)

    _ask(kernel, sym, "como fazer o reembolso do Zeca?")

    system, user = seen[0][0]["content"], seen[0][-1]["content"]
    assert "## Relevant Memories" in system and REFUND in system
    assert user == "como fazer o reembolso do Zeca?"
    kernel.shutdown()


def test_in_the_user_mode_it_goes_before_the_message(tmp_path: Path) -> None:
    kernel, sym, seen = _setup(tmp_path, turn_context="user")

    session_id = _ask(
        kernel, sym, "como fazer o reembolso do Zeca?", extra_context={"pagina": "pedido 7"}
    )

    system, user = seen[0][0]["content"], seen[0][-1]["content"]
    assert REFUND not in system and "pedido 7" not in system
    assert "## Relevant Memories" not in system and "## Context" not in system
    assert user.startswith(OPEN + "\n## Context\n\n### pagina\npedido 7\n\n## Relevant Memories")
    assert f"- {REFUND}" in user
    assert user.endswith(CLOSE + "\n\ncomo fazer o reembolso do Zeca?")
    # The block is for the model in this turn: the transcript keeps what the user wrote.
    stored = [m["content"] for m in kernel.inspector.list_messages(session_id) if m["role"] == "user"]
    assert stored == ["como fazer o reembolso do Zeca?"]
    kernel.shutdown()


def test_the_system_prompt_is_the_same_in_every_session(tmp_path: Path) -> None:
    by_mode: dict[str, set[str]] = {}
    for mode in ("system", "user"):
        kernel, sym, seen = _setup(tmp_path / mode, turn_context=mode)
        _ask(kernel, sym, "como fazer o reembolso do Zeca?")
        _ask(kernel, sym, "qual a entrega da Bia?")
        by_mode[mode] = {messages[0]["content"] for messages in seen}
        kernel.shutdown()

    assert len(by_mode["system"]) == 2
    assert len(by_mode["user"]) == 1


def test_the_hosts_history_stays_as_messages_without_a_block(tmp_path: Path) -> None:
    kernel, sym, seen = _setup(tmp_path, turn_context="user")
    session = kernel.start_session(sym.id)
    kernel.message(session.id, "como fazer o reembolso do Zeca?")
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in kernel.inspector.list_messages(session.id)
    ]

    kernel.message(
        session.id, "qual a entrega da Bia?", extra_context={"conversation_history": history}
    )

    _system, earlier, reply, current = (m["content"] for m in seen[1])
    assert earlier == "como fazer o reembolso do Zeca?"
    assert reply == "ok"
    assert current.startswith(OPEN + "\n## Relevant Memories") and SHIPPING in current
    assert "conversation_history" not in current
    kernel.shutdown()


def test_with_nothing_to_carry_the_two_modes_send_the_same(tmp_path: Path) -> None:
    sent = []
    for mode in ("system", "user"):
        seen: list[list[dict]] = []
        llm = ScriptedLLM(lambda i, messages, seen=seen: seen.append(list(messages)) or "ok")
        kernel = make_kernel(tmp_path / mode, llm, runtime_context="off", turn_context=mode)
        sym = kernel.create_symbiote(name="a", role="assistant")
        _ask(kernel, sym, "oi")
        sent.append(seen[0])
        kernel.shutdown()

    assert sent[0] == sent[1]


def test_an_unknown_mode_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        make_kernel(tmp_path, ScriptedLLM(lambda i, m: "ok"), turn_context="tool")
    with pytest.raises(ValidationError):
        ChatRunner(ScriptedLLM(lambda i, m: "ok"), turn_context="tool")
