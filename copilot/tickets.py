"""The ticket desk: tickets in one SQLite file (X3 groundwork, A8 and A9).

Feature 5 only needs three moves: create a ticket, fetch one, list a customer's
own. Feature 6 grows this same class with the T-rules (statuses, handover,
triage, one open ticket per issue, refund tickets, staff commands) — the column
set here already carries every T2 field so no migration is needed then.

Two desks with two files never share tickets (no globals): each app builds its
own.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# T2: every field a ticket has. Feature 6 fills the ones this feature leaves set.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT UNIQUE NOT NULL,
    customer_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    summary TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'other',
    priority TEXT NOT NULL DEFAULT 'normal',
    status TEXT NOT NULL DEFAULT 'open',
    order_id TEXT,
    chat_summary TEXT NOT NULL DEFAULT '',
    staff_reply TEXT,
    internal_note TEXT,
    refund_sku TEXT,
    refund_amount INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT
)
"""


class TicketDesk:
    """Tickets saved in SQLite: create, fetch, list one customer's own."""

    def __init__(self, db_path: str = ":memory:") -> None:
        """Open (and create when needed) the ticket database.

        Args:
            db_path: the SQLite file from the ``DB_PATH`` setting, or
                ``":memory:"`` for a desk that dies with the process (tests).
        """
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        self._db.commit()

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a ticket and return the desk's standard answer (A9, T2).

        Args:
            customer_id: who the ticket is for — always the session's customer.
            reason: not_found, asked_for_human, safety, legal, refund_review,
                chat_flagged or tool_error.
            summary: one line describing the problem (1 to 200 characters).
            category: the R16 category; "other" until triage says otherwise.
            priority: low, normal, high or urgent. None means normal (Feature 6
                takes the higher of the reason's priority and this one).
            order_id: the order the ticket is about, if there is one.
            chat_summary: a short chat summary with personal data hidden.
            refund: ``{"sku", "amount", "refund_reason"}`` for refund tickets
                (Feature 6 stores it; this feature never creates one).

        Returns:
            ``{"ok": True, "ticket_id": "T-0001", "status": "open", "existing": False}``.
        """
        next_row = self._db.execute(
            "SELECT IFNULL(MAX(id), 0) + 1 AS next FROM tickets"
        ).fetchone()
        ticket_id = f"T-{int(next_row['next']):04d}"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        refund = refund or {}
        self._db.execute(
            "INSERT INTO tickets (ticket_id, customer_id, reason, summary, category, "
            "priority, status, order_id, chat_summary, refund_sku, refund_amount, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ticket_id,
                customer_id,
                reason,
                summary,
                category,
                priority or "normal",
                "open",
                order_id,
                chat_summary,
                refund.get("sku"),
                refund.get("amount"),
                now,
                now,
            ),
        )
        self._db.commit()
        return {"ok": True, "ticket_id": ticket_id, "status": "open", "existing": False}

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """One ticket with every T2 field as a dict, or None when it does not exist.

        Args:
            ticket_id: the ticket number, for example ``T-0001``.
        """
        row = self._db.execute(
            "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
        ).fetchone()
        return dict(row) if row else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Only this customer's tickets, only the fields customers may see (T10).

        Args:
            customer_id: the session's customer.

        Returns:
            Newest first: ``ticket_id``, ``status``, ``summary``, ``order_id``,
            ``staff_reply`` — never internal notes, never another customer's.
        """
        rows = self._db.execute(
            "SELECT ticket_id, status, summary, order_id, staff_reply FROM tickets "
            "WHERE customer_id = ? ORDER BY id DESC",
            (customer_id,),
        ).fetchall()
        return [dict(row) for row in rows]
