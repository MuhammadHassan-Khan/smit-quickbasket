"""The terminal front: the staff chat and the log commands (R27, L8).

    python -m copilot.cli chat          the chat: `new` = new chat, `exit` = stop
    python -m copilot.cli logs          the summary of the log (L7)
    python -m copilot.cli logs --last 20   the last 20 lines, easy to read (L8)
    python -m copilot.cli rebuild-index    rebuild the help index (K5)
    python -m copilot.cli search "question"  search the help center (K6, K7)
    python -m copilot.cli staff tickets     the open tickets, urgent first (T11)
    python -m copilot.cli staff ticket T-0001 | reply | status | approve | reject

While the agent works, the chat shows which tools it is using; the reply is
printed only after the run has finished, because Feature 3 must check the
whole reply before anyone sees it (R27).
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from langgraph.types import Command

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


def _find_interrupt(updates: list[Any]) -> Any | None:
    """Return the HITL interrupt hidden inside a stream's updates, if any."""
    for update in updates:
        if not isinstance(update, dict):
            continue
        interrupt = update.get("__interrupt__")
        if interrupt:
            return interrupt[0]
    return None


def _refund_details(interrupt: Any) -> dict[str, str] | None:
    """The ``issue_refund`` details a human must approve or reject (G8)."""
    for action_request in (interrupt.value or {}).get("action_requests", []):
        if action_request.get("name") == "issue_refund":
            args = action_request.get("args", {}) or {}
            return {
                "order_id": str(args.get("order_id", "")),
                "sku": str(args.get("sku", "")),
                "reason": str(args.get("reason", "")),
            }
    return None


def _text_of_updates(updates: list[Any]) -> str:
    """The last plain-text AI message produced while the agent worked (R27)."""
    reply = ""
    for update in updates:
        if not isinstance(update, dict):
            continue
        for node_state in update.values():
            messages: Any = None
            if isinstance(node_state, dict):
                messages = node_state.get("messages")
            elif isinstance(node_state, list):
                messages = node_state
            if not messages:
                continue
            for message in messages:
                if getattr(message, "type", "") != "ai":
                    continue
                tool_calls = getattr(message, "tool_calls", None) or []
                if tool_calls:
                    continue
                text = _text_of(message)
                if text:
                    reply = text
    return reply


def _ask(
    agent: Any,
    text: str,
    thread_id: str,
    write: Callable[[str], None],
    input_fn: Callable[[str], str] = input,
    log_path: str | Path = DEFAULT_LOG,
) -> str:
    """Send one message and show the tool steps while the agent works (R27).

    If the agent pauses for a refund approval (G8), the staff member is shown
    the details and asked to approve or reject; the decision is logged (L6)
    and the run is resumed. The reply is returned only after the whole run -
    including every safety check - has finished.
    """
    config = {"configurable": {"thread_id": thread_id}}
    resume_command: Command | None = None

    while True:
        if resume_command is None:
            updates = list(
                agent.stream(
                    {"messages": [("human", text)]},
                    config=config,
                    stream_mode="updates",
                )
            )
            for call in _tool_calls_in(updates):
                write(f"  ... using {call.get('name', 'a tool')}")
            reply = _text_of_updates(updates)
        else:
            result = agent.invoke(resume_command, config=config, version="v2")
            resume_command = None
            updates = _updates_from(result)
            reply = _text_of_updates(updates)

        interrupt = _find_interrupt(updates)
        # After a resume the graph may interrupt again (another refund request);
        # GraphOutput carries those in .interrupts, handled on the next loop.
        if interrupt is None and resume_command is not None:
            interrupts = getattr(result, "interrupts", None) or ()
            if interrupts:
                interrupt = interrupts[0]
        if interrupt is None:
            return reply or ""

        # G8: the agent pauses before issue_refund. Show the details, ask staff.
        details = _refund_details(interrupt)
        if details is None:
            # An interrupt we don't know how to handle: stop politely.
            return "I'm sorry, I need a decision I cannot process here."

        write(
            "Refund awaiting your approval: "
            f"order {details['order_id']}, item {details['sku']}, "
            f"reason: {details['reason']}."
        )
        decision_input = (input_fn("Approve or reject? ") or "").strip().lower()
        if decision_input.startswith("reject"):
            decision = {"type": "reject", "message": decision_input[len("reject"):].strip() or "not approved"}
            reason = decision["message"]
            write("Refund rejected. I'll explain that to the customer.")
        else:
            decision = {"type": "approve"}
            reason = "staff approved"
            write("Refund approved.")

        log_event(
            log_path,
            "approval",
            tool="issue_refund",
            decision=decision["type"],
            reason=reason,
            thread_id=thread_id,
        )
        resume_command = Command(resume={"decisions": [decision]})


def _tool_calls_in(updates: list[Any]) -> list[dict[str, Any]]:
    """The tool calls the agent asked to run, in order (R27 tool steps)."""
    calls: list[dict[str, Any]] = []
    for update in updates:
        if not isinstance(update, dict):
            continue
        for node_state in update.values():
            if not isinstance(node_state, dict):
                continue
            for message in node_state.get("messages", []):
                if getattr(message, "type", "") != "ai":
                    continue
                for call in getattr(message, "tool_calls", None) or []:
                    calls.append(call)
    return calls


def _updates_from(result: Any) -> list[Any]:
    """Treat a resumed run's result as a single update list for reply extraction."""
    if isinstance(result, dict):
        return [result]
    # GraphOutput from langgraph: .value holds the state dict.
    value = getattr(result, "value", None)
    if isinstance(value, dict):
        return [value]
    return []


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
        reply = _ask(agent, text, thread_id, write, input_fn=input_fn, log_path=log_path)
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


def rebuild_index_command(
    *,
    write: Callable[[str], None] = print,
    embeddings: Any | None = None,
    client: Any | None = None,
    folder: str | Path = "data/help",
) -> int:
    """Throw the help index away and build it again from the pages (K5).

    Args:
        write: shows one line to staff.
        embeddings: the embedding model. None means ``get_embeddings()``.
        client: the vector store. None means ``get_vector_client()``.
        folder: the help pages folder.

    Returns:
        0 when the counts were printed, 1 when the store could not be reached.
    """
    from copilot.config import get_embeddings, get_vector_client
    from copilot.knowledge import build_index

    chosen_embeddings = embeddings if embeddings is not None else get_embeddings()
    chosen_client = client if client is not None else get_vector_client()
    try:
        counts = build_index(chosen_client, chosen_embeddings, folder=folder)
    except Exception as exc:
        write(f"The help center cannot be reached: {exc}")
        return 1
    write(f"pages: {counts['pages']}, chunks: {counts['chunks']}")
    return 0


def search_command(
    question: str,
    *,
    write: Callable[[str], None] = print,
    embeddings: Any | None = None,
    client: Any | None = None,
    min_score: float | None = None,
) -> int:
    """Search the help center from the terminal (K6, K7, K8).

    Args:
        question: what to look for.
        write: shows the results to staff.
        embeddings: the embedding model. None means ``get_embeddings()``.
        client: the vector store. None means ``get_vector_client()``.
        min_score: the cutoff. None means the MIN_SCORE setting (default 0.6).

    Returns:
        0 when the answer was shown (found or "not found"), 1 when the store
        could not be reached, 2 when MIN_SCORE is not a number.
    """
    from copilot.config import get_embeddings, get_vector_client
    from copilot.knowledge import HelpSearch

    chosen_embeddings = embeddings if embeddings is not None else get_embeddings()
    chosen_client = client if client is not None else get_vector_client()

    cutoff = min_score
    if cutoff is None:
        # the constructors above load .env, so MIN_SCORE is in the environment now
        raw = (os.environ.get("MIN_SCORE") or "").strip()
        try:
            cutoff = float(raw) if raw else 0.6
        except ValueError:
            write(f"MIN_SCORE must be a number (got {raw!r}). Use 0.6.")
            return 2

    found = HelpSearch(chosen_client, chosen_embeddings, min_score=cutoff).search(question)

    if found["error"]:
        write(found["error"])
        return 1
    if not found["found"]:
        write("not found")
        return 0
    for result in found["results"]:
        write(f"[{result['score']:.2f}] {result['source']} — {result['text']}")
    return 0


def staff_command(
    args: list[str],
    *,
    write: Callable[[str], None] = print,
    desk: Any | None = None,
    store: Any | None = None,
    log_path: str | Path | None = None,
) -> int:
    """The staff desk from the terminal: list, open, reply, status, approve, reject (T11).

    Args:
        args: the words typed after ``staff``.
        write: shows one line to staff (``print`` in the app, a list in tests).
        desk: the ticket desk. None means the ``DB_PATH`` file from the settings.
        store: the store that pays an approved refund. None means the settings.
        log_path: where the desk's T12 events go. None means no logging (a
            test that passes its own desk).

    Returns:
        0 when the command ran, 1 when the ticket was not found or refused,
        2 when the arguments were wrong.
    """
    from copilot.config import get_setting
    from copilot.tickets import TicketDesk, approve_refund_ticket, reject_refund_ticket

    if not args:
        write(
            "Usage: staff {tickets | ticket T-0001 | reply T-0001 \"text\" | "
            "status T-0001 <status> | approve T-0001 | reject T-0001 \"reason\"}"
        )
        return 2

    db_path = get_setting("DB_PATH", "db/quickbasket.db")
    chosen_desk = desk if desk is not None else TicketDesk(db_path, log_path=log_path)
    if store is None:
        from copilot.config import store_today

        store = Store(data_dir="data", today=store_today() or None, db_path=db_path)

    sub = args[0]
    if sub == "tickets":
        tickets = chosen_desk.open_tickets()
        if not tickets:
            write("No open tickets.")
            return 0
        for ticket in tickets:
            write(
                f"{ticket['ticket_id']}  {ticket['priority']:<7}  {ticket['status']:<20}  "
                f"{ticket['customer_id']}  {ticket['order_id'] or '-'}  {ticket['summary']}"
            )
        return 0

    if sub == "ticket":
        if len(args) < 2:
            write("staff ticket needs a ticket number, for example staff ticket T-0001")
            return 2
        row = chosen_desk.get(args[1])
        if row is None:
            write(f"No ticket {args[1]}.")
            return 1
        for key, value in row.items():
            if value not in (None, ""):
                write(f"{key}: {value}")
        return 0

    if sub == "reply":
        if len(args) < 3:
            write('staff reply needs a number and the text, for example staff reply T-0001 "Your rider is on the way"')
            return 2
        result = chosen_desk.reply(args[1], " ".join(args[2:]))
        if not result.get("ok"):
            write(result.get("error", "The reply was refused."))
            return 1
        write(f"{args[1]} is now waiting_on_customer.")
        return 0

    if sub == "status":
        if len(args) < 3:
            write("staff status needs a number and a status, for example staff status T-0001 resolved")
            return 2
        result = chosen_desk.set_status(args[1], args[2])
        if not result.get("ok"):
            write(result.get("error", "The status change was refused."))
            return 1
        write(f"{args[1]} is now {args[2]}.")
        return 0

    if sub == "approve":
        if len(args) < 2:
            write("staff approve needs a ticket number, for example staff approve T-0001")
            return 2
        result = approve_refund_ticket(chosen_desk, store, args[1])
        if not result.get("ok"):
            write(result.get("error", "The refund was not paid."))
            return 1
        write(f"Refund {result['refund_id']} paid: Rs {result['amount']}. {args[1]} is resolved.")
        return 0

    if sub == "reject":
        if len(args) < 3:
            write('staff reject needs a number and a reason, for example staff reject T-0001 "already refunded"')
            return 2
        result = reject_refund_ticket(chosen_desk, args[1], " ".join(args[2:]))
        if not result.get("ok"):
            write(result.get("error", "The ticket was not rejected."))
            return 1
        write(f"{args[1]} is resolved.")
        return 0

    write(f"Unknown staff command: {sub!r}. Use tickets, ticket, reply, status, approve or reject.")
    return 2


def main(
    argv: list[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    log_path: str | Path = DEFAULT_LOG,
    model: Any | None = None,
    store: Store | None = None,
    desk: Any | None = None,
) -> int:
    """Run one command from the terminal (R27, L8).

    Args:
        argv: the arguments; None means ``sys.argv[1:]``.
        input_fn: reads one line, passed on to ``chat``.
        write: shows one line, passed on to the log and staff commands.
        log_path: the log file for ``logs``, the chat and the staff desk's T12 events.
        model: the chat model for ``chat`` and ``triage`` (tests pass the fake).
        store: the store for ``chat`` and the staff desk's refunds.
        desk: the ticket desk for the staff commands (tests pass one).

    Returns:
        0 when the command ran, 2 when the arguments were wrong.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        write(
            "Usage: python -m copilot.cli "
            "{chat | logs [--last N] | triage \"message\" | rebuild-index | search \"question\" | staff ...}"
        )
        return 2

    command = args[0]
    if command == "chat":
        chat(input_fn=input_fn, write=write, model=model, store=store, log_path=log_path)
        return 0

    if command == "rebuild-index":
        return rebuild_index_command(write=write)

    if command == "search":
        if len(args) < 2:
            write('search needs a question, for example search "How much is delivery?"')
            return 2
        return search_command(" ".join(args[1:]), write=write)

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

    if command == "staff":
        return staff_command(args[1:], write=write, desk=desk, store=store, log_path=log_path)

    write(f"Unknown command: {command!r}. Use chat, logs, triage, rebuild-index, search or staff.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
