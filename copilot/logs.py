"""Everything the copilot does, one JSON line at a time (L1 to L8).

One file, one line per event, in JSON Lines format (TECH-REQUIREMENTS
section 6). Every line carries the time, the level, the event name and the
chat's thread ID (L2). Personal data is hidden before anything is written,
including inside dicts and lists, and message text is cut to 500 characters
(200 for blocked messages) (L4). The summary for `python -m copilot.cli
logs` lives here too (L7).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii

# L3: the level each event from section 6 is logged with. An event that is not
# in this table (a future one) uses the level the caller passed.
_EVENT_LEVELS: dict[str, str] = {
    "message_in": "INFO",
    "message_out": "INFO",
    "tool_call": "INFO",
    "approval": "INFO",
    "guardrail_blocked": "WARNING",
    "prompt_leak_blocked": "WARNING",
    "chat_flagged": "WARNING",
    "error": "ERROR",
}

# L4: fields that are ours and can never hold personal data. Everything else
# is masked before it is written.
_PLAIN_FIELDS: frozenset[str] = frozenset({"time", "level", "event", "thread_id"})

# L4: a field with one of these names is never written, whatever it holds.
_SECRET_FIELDS: frozenset[str] = frozenset(
    {"api_key", "apikey", "key", "token", "secret", "authorization", "password"}
)

# L4: an API key from Google AI Studio looks like "AIza...".
_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")

# L4: message text is cut to 500 characters, blocked messages to 200.
_TEXT_LIMIT = 500
_TEXT_LIMITS: dict[str, int] = {"guardrail_blocked": 200}


def _hide(value: Any) -> Any:
    """Hide personal data and API keys in one value, dicts and lists included.

    Args:
        value: any field of a log line (text, a dict of tool arguments, ...).

    Returns:
        The same value with every string masked through ``mask_pii`` (R5) and
        any ``AIza...`` key replaced by ``[API_KEY]``. Numbers, booleans and
        None pass through untouched.
    """
    if isinstance(value, str):
        return mask_pii(_API_KEY_RE.sub("[API_KEY]", value))
    if isinstance(value, dict):
        return {
            key: ("[HIDDEN]" if str(key).lower() in _SECRET_FIELDS else _hide(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_hide(item) for item in value]
    return value


def log_event(path: str | Path, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one event to the log file and return the line that was written.

    The folder is created if it does not exist yet (L1), the file is opened in
    append mode so old lines are never rewritten, and every line is one JSON
    object with ``time`` (ISO format), ``level``, ``event`` and, when there is
    a chat, ``thread_id`` (L2). Personal data and API keys are hidden in every
    value, also inside dicts and lists, and ``text`` is cut to 500 characters
    (200 for blocked messages) (L4).

    Args:
        path: the log file, for example ``logs/copilot.jsonl``.
        event: the event name from section 6, for example ``message_in``.
        level: ``INFO``, ``WARNING`` or ``ERROR``. Events from section 6 get
            their level from the table (L3); this argument is used for any
            other event.
        **fields: any details the event carries, for example ``text`` or
            ``tool``. For ``message_in`` the ``chars`` length is added when
            the caller does not pass one.

    Returns:
        The dict that was written to the file.
    """
    entry: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": _EVENT_LEVELS.get(event, level),
        "event": event,
    }
    entry.update(fields)

    # L3: a message_in line also says how long the message was.
    if event == "message_in" and "chars" not in entry and "text" in entry:
        entry["chars"] = len(str(entry["text"]))

    # L4: hide personal data and keys everywhere before anything is written.
    entry = {
        key: (
            value
            if key in _PLAIN_FIELDS
            else ("[HIDDEN]" if key.lower() in _SECRET_FIELDS else _hide(value))
        )
        for key, value in entry.items()
    }

    # L4: message text is cut to 500 characters (200 for blocked messages).
    if isinstance(entry.get("text"), str):
        entry["text"] = entry["text"][: _TEXT_LIMITS.get(event, _TEXT_LIMIT)]

    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return entry


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count what happened in the log file (L7).

    Args:
        path: the log file, for example ``logs/copilot.jsonl``.

    Returns:
        Exactly these eight counts: ``messages_in``, ``messages_out``,
        ``tool_calls``, ``tool_errors`` (tool calls with ``ok`` false),
        ``blocked`` (guardrail and prompt-leak blocks), ``refunds_approved``
        (``issue_refund`` approved or automatic), ``refunds_rejected`` and
        ``errors`` (lines with level ERROR). A missing file gives all zeros.
    """
    counts: dict[str, int] = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }

    file = Path(path)
    if not file.exists():
        return counts

    for line in file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue  # a broken line never breaks the summary
        if not isinstance(entry, dict):
            continue

        event = entry.get("event")
        if event == "message_in":
            counts["messages_in"] += 1
        elif event == "message_out":
            counts["messages_out"] += 1
        elif event == "tool_call":
            counts["tool_calls"] += 1
            if not entry.get("ok", True):
                counts["tool_errors"] += 1
        elif event in ("guardrail_blocked", "prompt_leak_blocked"):
            counts["blocked"] += 1
        elif event == "approval" and entry.get("tool") == "issue_refund":
            if entry.get("decision") in ("approve", "auto"):
                counts["refunds_approved"] += 1
            elif entry.get("decision") == "reject":
                counts["refunds_rejected"] += 1

        if entry.get("level") == "ERROR":
            counts["errors"] += 1

    return counts
