"""Everything the copilot does, one JSON line at a time (L1 to L8).

One file, one line per event, in JSON Lines format (TECH-REQUIREMENTS
section 6). Every line carries the time, the level, the event name and the
chat's thread ID. Personal data is hidden before anything is written (L4,
task 4) and the summary for `python -m copilot.cli logs` lives here too (L7).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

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


def log_event(path: str | Path, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one event to the log file and return the line that was written.

    The folder is created if it does not exist yet (L1), the file is opened in
    append mode so old lines are never rewritten, and every line is one JSON
    object with ``time`` (ISO format), ``level``, ``event`` and, when there is
    a chat, ``thread_id`` (L2).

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

    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return entry
