"""The ticket desk: tickets in SQLite, hand-over detection, triage and refunds (T1-T13, X3, X4).

Rules covered here: T1/T2 (one SQLite file, every field), T3 (status table),
T4/T5 (when a message hands over to the team), T6/X4 (every ticket triaged,
a triage failure never loses a ticket), T7 (one open ticket per issue), T10
(customers see only their own), T11 (the staff moves, approving re-checks
every refund rule), T12 (the new log events).

Feature 5 created the skeleton (create/get/for_customer on the contract's
signature); this feature adds the validation, the dedup, the status rules,
the staff moves and the two refund decisions. Two desks with two files never
share tickets (no globals): each app builds its own.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from copilot.logs import log_event
from copilot.store import normalize_order_id
from copilot.triage import (
    CATEGORIES,
    PRIORITIES,
    _LEGAL_WORDS,
    _SAFETY_WORDS,
    triage_message,
)

# T4: the seven reasons and the priority each one carries by itself.
REASONS: dict[str, str] = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

# T3: the statuses and the changes each one allows. "closed" is final.
STATUSES: tuple[str, ...] = ("open", "in_progress", "waiting_on_customer", "resolved", "closed")
MOVES: dict[str, tuple[str, ...]] = {
    "open": ("in_progress", "waiting_on_customer", "resolved"),
    "in_progress": ("waiting_on_customer", "resolved"),
    "waiting_on_customer": ("in_progress", "resolved"),
    "resolved": ("closed", "in_progress"),
    "closed": (),
}

# T5: asking for a person, any capitals and extra spaces are fine.
_PEOPLE_PHRASES: tuple[str, ...] = (
    "human",
    "real person",
    "talk to someone",
    "talk to a person",
    "customer care",
    "manager",
    "agent se baat",
    "insaan se baat",
    "kisi se baat",
    "banday se baat",
)

# The reasons that mean "the customer is handed over to the team" (T4) -> `escalated`.
_HANDOVER_REASONS: frozenset[str] = frozenset({"safety", "legal", "asked_for_human"})

_MAX_SUMMARY = 200
_MAX_CHAT_SUMMARY = 500

# T2: every field a ticket has. The refund columns came with Feature 6 (T8).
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
    refund_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
)
"""


def _phrase_in(phrase: str, text: str) -> bool:
    """True when ``phrase`` appears in ``text`` as a whole phrase (T5, R21, R22)."""
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


def detect_handover(text: str) -> str | None:
    """Say whether this message must hand over to the team (T4, T5).

    Checked in the contract's order: safety first, then legal, then a request
    for a person. Anything else returns None and the assistant just answers.

    Args:
        text: the customer's message.

    Returns:
        ``"safety"``, ``"legal"``, ``"asked_for_human"`` or ``None``.
    """
    normalized = " ".join(str(text or "").lower().split())
    if any(_phrase_in(word, normalized) for word in _SAFETY_WORDS):
        return "safety"
    if any(_phrase_in(word, normalized) for word in _LEGAL_WORDS):
        return "legal"
    if any(_phrase_in(phrase, normalized) for phrase in _PEOPLE_PHRASES):
        return "asked_for_human"
    return None


def _higher(first: str, second: str | None) -> str:
    """The higher of two priorities (T6): low < normal < high < urgent."""
    if second is None:
        return first
    return second if PRIORITIES.index(second) > PRIORITIES.index(first) else first


class TicketDesk:
    """Tickets saved in SQLite: create, fetch, list, move, reply, approve (T1-T11)."""

    def __init__(self, db_path: str = ":memory:", log_path: str | Path | None = None) -> None:
        """Open (and create when needed) the ticket database.

        Args:
            db_path: the SQLite file from the ``DB_PATH`` setting, or
                ``":memory:"`` for a desk that dies with the process (tests).
            log_path: where the T12 events are written. ``None`` means the
                desk does not log (a test that only checks the database).
        """
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        # databases from Feature 5 have no refund columns yet
        columns = {row["name"] for row in self._db.execute("PRAGMA table_info(tickets)")}
        if "refund_reason" not in columns:
            self._db.execute("ALTER TABLE tickets ADD COLUMN refund_reason TEXT")
        self._db.commit()
        self._log_path = log_path

    def log(self, event: str, **fields: Any) -> None:
        """Write one desk event in the Phase 1 line format, when this desk logs (T12)."""
        if self._log_path:
            log_event(self._log_path, event, **fields)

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
        """Create a ticket, or return the open one that already covers this issue (T2, T6, T7).

        Args:
            customer_id: who the ticket is for — always the session's customer.
            reason: one of the seven T4 reasons (``REASONS``).
            summary: one line, 1 to 200 characters.
            category: the R16 category; triage normally fills it.
            priority: low, normal, high or urgent. The kept priority is the
                higher of ``REASONS[reason]`` and this one (T6).
            order_id: the order the ticket is about, if there is one.
            chat_summary: a short chat summary with personal data hidden; cut
                to 500 characters (T2).
            refund: ``{"sku", "amount", "refund_reason"}`` for refund tickets (T8).

        Returns:
            ``{"ok": True, "ticket_id", "status", "existing"}`` or
            ``{"ok": False, "error"}``. ``existing: True`` means T7 found the
            open ticket for this issue: a note was added, no new number.
        """
        summary = str(summary or "")
        if not 1 <= len(summary) <= _MAX_SUMMARY:
            return {"ok": False, "error": "The summary must be 1 to 200 characters."}

        key = normalize_order_id(order_id) if order_id else None
        already = self.open_issue(customer_id, reason, key)
        if already:
            self.add_note(already["ticket_id"], summary)
            return {"ok": True, "ticket_id": already["ticket_id"], "status": already["status"], "existing": True}

        refund = refund or {}
        kept_priority = _higher(REASONS.get(reason, "normal"), priority)
        kept_category = category if category in CATEGORIES else "other"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        next_row = self._db.execute("SELECT IFNULL(MAX(id), 0) + 1 AS next FROM tickets").fetchone()
        ticket_id = f"T-{int(next_row['next']):04d}"
        self._db.execute(
            "INSERT INTO tickets (ticket_id, customer_id, reason, summary, category, "
            "priority, status, order_id, chat_summary, refund_sku, refund_amount, "
            "refund_reason, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ticket_id,
                customer_id,
                reason,
                summary,
                kept_category,
                kept_priority,
                "open",
                key,
                str(chat_summary or "")[:_MAX_CHAT_SUMMARY],
                refund.get("sku"),
                refund.get("amount"),
                refund.get("refund_reason"),
                now,
                now,
            ),
        )
        self._db.commit()
        self.log("ticket_created", ticket_id=ticket_id, reason=reason, priority=kept_priority)
        if refund:
            self.log("refund_ticket", ticket_id=ticket_id, amount=refund.get("amount"))
        return {"ok": True, "ticket_id": ticket_id, "status": "open", "existing": False}

    def open_issue(self, customer_id: str, reason: str, order_id: str | None = None) -> dict[str, Any] | None:
        """The customer's still-open ticket for this order, or for this reason when there is none (T7, T4-b).

        Args:
            customer_id: the session's customer.
            reason: the ticket reason the ticket must carry when there is no order.
            order_id: the order the ticket is about, in any form; None means the
                reason decides. Shared by ``create`` and the T4-b guard in the
                customer agent, so both always see the same "already handed
                over" answer.
        """
        key = normalize_order_id(order_id) if order_id else None
        if key:
            row = self._db.execute(
                "SELECT * FROM tickets WHERE customer_id = ? AND order_id = ? "
                "AND status NOT IN ('resolved', 'closed') ORDER BY id DESC LIMIT 1",
                (customer_id, key),
            ).fetchone()
        else:
            row = self._db.execute(
                "SELECT * FROM tickets WHERE customer_id = ? AND reason = ? AND order_id IS NULL "
                "AND status NOT IN ('resolved', 'closed') ORDER BY id DESC LIMIT 1",
                (customer_id, reason),
            ).fetchone()
        return dict(row) if row else None

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """One ticket with every T2 field as a dict, or None when it does not exist.

        Args:
            ticket_id: the ticket number, for example ``T-0001``.
        """
        row = self._db.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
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

    def open_tickets(self) -> list[dict[str, Any]]:
        """The queue staff work from: not resolved or closed, urgent first, then oldest (T11)."""
        rows = self._db.execute(
            "SELECT * FROM tickets WHERE status NOT IN ('resolved', 'closed') "
            "ORDER BY CASE priority WHEN 'urgent' THEN 0 ELSE 1 END, created_at ASC, id ASC"
        ).fetchall()
        return [dict(row) for row in rows]

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        """Move a ticket to another status, but only when the T3 table allows it.

        Args:
            ticket_id: the ticket number.
            status: the new status.

        Returns:
            ``{"ok": True}`` or ``{"ok": False, "error"}`` — unknown ticket,
            unknown status or a move T3 does not allow.
        """
        row = self.get(ticket_id)
        if row is None:
            return {"ok": False, "error": f"No ticket {ticket_id}."}
        if status not in STATUSES:
            return {"ok": False, "error": f"Unknown status {status!r}. Use one of: {', '.join(STATUSES)}."}
        if status not in MOVES[row["status"]]:
            return {"ok": False, "error": f"A {row['status']} ticket cannot become {status}."}
        self._db.execute(
            "UPDATE tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
            (status, datetime.now(timezone.utc).isoformat(timespec="seconds"), ticket_id),
        )
        self._db.commit()
        self.log("ticket_updated", ticket_id=ticket_id, status=status)
        return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Save a staff reply and move the ticket to waiting_on_customer (T11).

        Args:
            ticket_id: the ticket number.
            text: what staff answered the customer.

        Returns:
            ``{"ok": True, "ticket_id", "status"}`` or ``{"ok": False, "error"}``:
            resolved and closed tickets never take a reply (T3).
        """
        row = self.get(ticket_id)
        if row is None:
            return {"ok": False, "error": f"No ticket {ticket_id}."}
        if row["status"] in ("resolved", "closed"):
            return {"ok": False, "error": f"A {row['status']} ticket cannot get a reply."}
        self._db.execute(
            "UPDATE tickets SET staff_reply = ?, status = 'waiting_on_customer', updated_at = ? "
            "WHERE ticket_id = ?",
            (str(text), datetime.now(timezone.utc).isoformat(timespec="seconds"), ticket_id),
        )
        self._db.commit()
        self.log("ticket_updated", ticket_id=ticket_id, status="waiting_on_customer")
        return {"ok": True, "ticket_id": ticket_id, "status": "waiting_on_customer"}

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Append to the internal note — staff only, never shown to a customer (T7, T10).

        Args:
            ticket_id: the ticket number.
            text: the note to add.
        """
        row = self.get(ticket_id)
        if row is None:
            return {"ok": False, "error": f"No ticket {ticket_id}."}
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        previous = str(row["internal_note"] or "")
        note = f"{previous}\n{stamp} {text}".strip()
        self._db.execute(
            "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
            (note, stamp, ticket_id),
        )
        self._db.commit()
        return {"ok": True}


def create_triaged_ticket(
    desk: TicketDesk,
    model: Any,
    text: str,
    customer_id: str,
    reason: str,
    summary: str | None = None,
    order_id: str | None = None,
    chat_summary: str = "",
    refund: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Triage one message and create its ticket — the one path every hand-over takes (T6, T12, X4).

    The triage fills category, priority, order ID and summary (R19 to R23);
    ``desk.create`` keeps the higher of the reason's priority and triage's (T6).
    If triage fails for any reason the ticket is still created with the
    reason's defaults: a ticket is never lost because of triage (X4).

    Args:
        desk: the ticket desk.
        model: the chat model used for triage; ``None`` skips triage.
        text: the customer message (or the summary) to triage.
        customer_id: the session's customer.
        reason: one of the seven T4 reasons.
        summary: a ready-made summary; the triage's one is used when missing.
        order_id: the order the ticket is about, if there is one.
        chat_summary: the (masked) chat text kept with the ticket, cut to 500.
        refund: ``{"sku", "amount", "refund_reason"}`` for refund tickets.

    Returns:
        The ``desk.create`` result.
    """
    triage = None
    if model is not None:
        try:
            triage = triage_message(str(text or ""), model)
        except Exception:
            triage = None  # X4: keep the reason's defaults, create anyway

    if summary is None:
        summary = (triage.summary if triage else str(text or ""))[:_MAX_SUMMARY]

    result = desk.create(
        customer_id=customer_id,
        reason=reason,
        summary=summary,
        category=triage.category if triage else "other",
        priority=triage.priority if triage else None,
        order_id=order_id or (triage.order_id if triage else None),
        chat_summary=chat_summary,
        refund=refund,
    )
    if result.get("ok"):
        if reason in _HANDOVER_REASONS:
            desk.log("escalated", reason=reason, ticket_id=result["ticket_id"])
    return result


def approve_refund_ticket(desk: TicketDesk, store: Any, ticket_id: str) -> dict[str, Any]:
    """Pay a refund ticket: every refund rule runs again first (T11, R14).

    Args:
        desk: the ticket desk holding the refund ticket.
        store: the store that pays (and re-checks) the refund.
        ticket_id: the refund ticket to approve.

    Returns:
        ``{"ok": True, "refund_id", "amount"}`` with the ticket resolved, or
        ``{"ok": False, "error"}`` with nothing paid and the ticket untouched.
    """
    row = desk.get(ticket_id)
    if row is None:
        return {"ok": False, "error": f"No ticket {ticket_id}."}
    if not row.get("refund_sku"):
        return {"ok": False, "error": "This ticket is not a refund ticket."}
    if row["status"] not in ("open", "in_progress", "waiting_on_customer"):
        return {"ok": False, "error": f"A {row['status']} refund ticket cannot be approved."}
    if not row.get("order_id") or not row.get("refund_reason"):
        return {"ok": False, "error": "The refund details on this ticket are missing."}

    paid = store.issue_refund(row["order_id"], row["refund_sku"], row["refund_reason"])
    if not paid.get("ok"):
        return {"ok": False, "error": paid.get("error", "The refund could not be paid.")}

    moved = desk.set_status(ticket_id, "resolved")
    if not moved.get("ok"):
        # never leave paid money on an unresolved ticket
        return {"ok": False, "error": moved.get("error", "The ticket could not be resolved.")}
    desk.log("refund_paid", refund_id=paid["refund_id"], amount=paid["amount"])
    return {"ok": True, "refund_id": paid["refund_id"], "amount": paid["amount"]}


def reject_refund_ticket(desk: TicketDesk, ticket_id: str, reason: str) -> dict[str, Any]:
    """Reject a refund ticket: the reason becomes the staff reply and the ticket is resolved (T11).

    Args:
        desk: the ticket desk holding the refund ticket.
        ticket_id: the refund ticket to reject.
        reason: why staff rejected it; the customer sees it as the reply.

    Returns:
        ``{"ok": True, "ticket_id", "status": "resolved"}`` or
        ``{"ok": False, "error"}``.
    """
    row = desk.get(ticket_id)
    if row is None:
        return {"ok": False, "error": f"No ticket {ticket_id}."}
    if row["status"] not in ("open", "in_progress", "waiting_on_customer"):
        return {"ok": False, "error": f"A {row['status']} ticket cannot be rejected."}
    answered = desk.reply(ticket_id, f"Refund rejected: {reason}")
    if not answered.get("ok"):
        return answered
    moved = desk.set_status(ticket_id, "resolved")
    if not moved.get("ok"):
        return moved
    return {"ok": True, "ticket_id": ticket_id, "status": "resolved"}
