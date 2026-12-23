"""The terminal front: the staff chat and the log commands (R27, L8).

    python -m copilot.cli chat          the chat: `new` = new chat, `exit` = stop
    python -m copilot.cli logs          the summary of the log (L7)
    python -m copilot.cli logs --last 20   the last 20 lines, easy to read (L8)

While the agent works, the chat shows which tools it is using; the reply is
printed only after the run has finished, because Feature 3 must check the
whole reply before anyone sees it (R27).
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from copilot.agent import build_agent
from copilot.config import get_model
from copilot.logs import log_event, summarize_logs
from copilot.store import Store

DEFAULT_LOG = "logs/copilot.jsonl"


def _new_thread() -> str:
    """A fresh chat ID: a new chat shares nothing with the old one (R26)."""
    return uuid.uuid4().hex


def _text_of(message: Any) -> str:
    """The plain text of a model reply.

    Gemini 3 returns content as a list of blocks (with thought signatures in
    ``extras``), the fake model and other providers return a plain string.
    Staff must see text either way (R27).
    """
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type", "text") == "text"
        ]
        return "".join(parts).strip()
    return str(content).strip()


def _ask(agent: Any, text: str, thread_id: str, write: Callable[[str], None]) -> str:
    """Send one message and show the tool steps while the agent works (R27).

    Args:
        agent: the agent from ``build_agent``.
        text: what staff typed.
        thread_id: the chat this message belongs to (R26).
        write: shows one line to staff.

    Returns:
        The agent's final reply, printed by the caller only after the run has
        finished (the output check of Feature 3 needs the whole reply first).
    """
    reply = ""
    config = {"configurable": {"thread_id": thread_id}}
    updates = agent.stream({"messages": [("human", text)]}, config=config, stream_mode="updates")
    for update in updates:
        for node_state in update.values():
            if not isinstance(node_state, dict):
                continue
            for message in node_state.get("messages", []):
                if getattr(message, "type", "") != "ai":
                    continue
                tool_calls = getattr(message, "tool_calls", None) or []
                for call in tool_calls:
                    write(f"  ... using {call.get('name', 'a tool')}")
                if not tool_calls:
                    text_reply = _text_of(message)
                    if text_reply:
                        reply = text_reply
    return reply


def chat(
    *,
    input_fn: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    model: Any | None = None,
    store: Store | None = None,
    log_path: str | Path = DEFAULT_LOG,
) -> None:
    """Run the staff chat until staff type `exit` (R27).

    Args:
        input_fn: reads one line (``input`` in the app, a script in tests).
        write: shows one line to staff (``print`` in the app, a list in tests).
        model: the chat model. None means ``get_model()`` from the settings:
            the model is never created here (R29).
        store: the store the tools talk to. None means a fresh Store.
        log_path: where every message is written (section 6).
    """
    chosen_store = store if store is not None else Store()
    chosen_model = model if model is not None else get_model()
    agent = build_agent(chosen_model, chosen_store, log_path=log_path)
    thread_id = _new_thread()
    write("Copilot ready. Type new for a new chat, exit to stop.")

    while True:
        try:
            line = input_fn("You> ")
        except (StopIteration, EOFError):
            break
        text = (line or "").strip()
        if not text:
            continue

        command = text.lower()
        if command == "new":
            thread_id = _new_thread()
            write("--- new chat ---")
            continue
        if command == "exit":
            write("Goodbye.")
            break

        log_event(log_path, "message_in", text=text, thread_id=thread_id, chars=len(text))
        reply = _ask(agent, text, thread_id, write)
        log_event(log_path, "message_out", text=reply, thread_id=thread_id)
        write(f"Copilot> {reply}")


def show_summary(*, path: str | Path = DEFAULT_LOG, write: Callable[[str], None] = print) -> None:
    """Print the summary of the log file, one count per line (L7, L8)."""
    summary = summarize_logs(path)
    write(f"Summary of {path}:")
    for name, count in summary.items():
        write(f"{name:<20} {count}")


def show_last(*, path: str | Path = DEFAULT_LOG, n: int = 20, write: Callable[[str], None] = print) -> None:
    """Print the last n log lines in a readable form, not raw JSON (L8).

    Args:
        path: the log file.
        n: how many lines to show (the last ones).
        write: shows one line to staff.
    """
    file = Path(path)
    lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    shown = [line for line in lines if line.strip()][-n:]
    write(f"Last {len(shown)} lines of {path}:")
    for raw in shown:
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            write(raw)
            continue
        if not isinstance(entry, dict):
            write(raw)
            continue
        details = ", ".join(
            f"{key}={value}" for key, value in entry.items() if key not in {"time", "level", "event"}
        )
        write(
            f"{entry.get('time', '')}  {str(entry.get('level', '')):<7} "
            f"{entry.get('event', '')}  {details}"
        )


def triage_command(
    message: str,
    *,
    write: Callable[[str], None] = print,
    model: Any | None = None,
) -> int:
    """Print the triage result for one customer message (bonus, R19).

    Args:
        message: the customer's message.
        write: shows the result to staff.
        model: the chat model. None means ``get_model()`` from the settings.
    """
    from copilot.triage import triage_message

    chosen_model = model if model is not None else get_model()
    result = triage_message(message, chosen_model)
    write(
        f"category={result.category}  priority={result.priority}  "
        f"language={result.language}  order_id={result.order_id}  "
        f"needs_human={result.needs_human}\n  summary: {result.summary}"
    )
    return 0


def main(
    argv: list[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    log_path: str | Path = DEFAULT_LOG,
    model: Any | None = None,
    store: Store | None = None,
) -> int:
    """Run one command from the terminal (R27, L8).

    Args:
        argv: the arguments; None means ``sys.argv[1:]``.
        input_fn: reads one line, passed on to ``chat``.
        write: shows one line, passed on to the log commands.
        log_path: the log file for ``logs`` and the chat.
        model: the chat model for ``chat`` and ``triage`` (tests pass the fake).
        store: the store for ``chat``.

    Returns:
        0 when the command ran, 2 when the arguments were wrong.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        write("Usage: python -m copilot.cli {chat | logs [--last N] | triage \"message\"}")
        return 2

    command = args[0]
    if command == "chat":
        chat(input_fn=input_fn, write=write, model=model, store=store, log_path=log_path)
        return 0

    if command == "logs":
        if "--last" in args:
            position = args.index("--last")
            if position + 1 >= len(args):
                write("--last needs a number, for example --last 20")
                return 2
            try:
                count = int(args[position + 1])
            except ValueError:
                write("--last needs a number, for example --last 20")
                return 2
            show_last(path=log_path, n=count, write=write)
        else:
            show_summary(path=log_path, write=write)
        return 0

    if command == "triage":
        if len(args) < 2:
            write('triage needs a message, for example triage "where is my order"')
            return 2
        return triage_command(args[1], write=write, model=model)

    write(f"Unknown command: {command!r}. Use chat, logs or triage.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
