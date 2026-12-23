"""Ticket triage (bonus, rules R19 to R23).

One command reads one customer message and returns a fixed-shape triage:

    category, priority, language, order_id, summary, needs_human

The AI produces the first draft (one structured-output call), then plain Python
rules (R20 to R23) fix the order ID, the priority and the summary length.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from copilot.store import normalize_order_id

# R16: the six categories and four priorities.
CATEGORIES: tuple[str, ...] = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
PRIORITIES: tuple[str, ...] = ("low", "normal", "high", "urgent")

# R21: safety words make the priority urgent and need a human (whole words,
# any capitals). Compared against lower-cased text.
_SAFETY_WORDS: tuple[str, ...] = (
    "fire", "smoke", "spark", "sparks", "shock", "burn", "burnt",
    "poison", "poisoning", "vomit", "vomiting", "sick", "hospital",
    "aag", "dhuan", "dhuaan", "bimar", "bimaar", "ulti",
)

# R22: legal or public-complaint words make the priority at least high and
# need a human.
_LEGAL_WORDS: tuple[str, ...] = (
    "lawyer", "wakeel", "court", "police", "legal", "viral",
    "social media", "facebook", "tiktok",
)

_MAX_SUMMARY = 120


def _priority_rank(priority: str) -> int:
    return PRIORITIES.index(priority) if priority in PRIORITIES else 1


class TicketTriage(BaseModel):
    """One customer message, triaged into a fixed shape (R19, R16).

    Args:
        category: one of the six R16 categories.
        priority: low, normal, high or urgent.
        language: english, urdu, roman_urdu or mixed.
        order_id: like QB-1001, or none.
        summary: one line, at most 120 characters (R23).
        needs_human: whether a human must handle this ticket.
    """

    model_config = {"extra": "forbid"}

    category: str = Field(description="One of: order_status, refund, delivery_problem, product_question, complaint, other.")
    priority: str = Field(description="One of: low, normal, high, urgent.")
    language: str = Field(description="One of: english, urdu, roman_urdu, mixed.")
    order_id: str | None = Field(default=None, description="Like QB-1001, or none.")
    summary: str = Field(description="One line, at most 120 characters.")
    needs_human: bool = Field(description="Whether a human must handle this ticket.")


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Apply R20 to R23 to an AI-produced triage, returning a new one.

    Rules (plain Python, whatever the AI said):
    - R20: normalise the order ID to QB-XXXX or none; if the AI missed it but
      the message has one, use the one in the message.
    - R21: any safety word -> priority urgent, needs_human true.
    - R22: any legal word -> priority at least high, needs_human true.
    - R23: cut the summary to at most 120 characters.

    Args:
        triage: the AI's structured triage.
        text: the customer's message, used to find a missed order ID and the
            safety / legal words.

    Returns:
        A new ``TicketTriage`` after the rules.
    """
    lowered = text.lower()

    # R20: order ID.
    order_id = triage.order_id
    if order_id is None:
        order_id = normalize_order_id(text)

    # R21: safety words -> urgent + human.
    needs_human = triage.needs_human
    priority = triage.priority
    if any(_whole_word(w, lowered) for w in _SAFETY_WORDS):
        priority = "urgent"
        needs_human = True

    # R22: legal words -> at least high + human.
    elif any(_whole_word(w, lowered) for w in _LEGAL_WORDS):
        if _priority_rank(priority) < _priority_rank("high"):
            priority = "high"
        needs_human = True

    # R23: summary length.
    summary = triage.summary
    if len(summary) > _MAX_SUMMARY:
        summary = summary[:_MAX_SUMMARY]

    return TicketTriage(
        category=triage.category,
        priority=priority,
        language=triage.language,
        order_id=order_id,
        summary=summary,
        needs_human=needs_human,
    )


def _whole_word(word: str, text: str) -> bool:
    """True if ``word`` appears in ``text`` as a whole word."""
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) is not None


def triage_message(text: str, model: Any) -> TicketTriage:
    """Triage one customer message (R19).

    Calls ``model.with_structured_output(TicketTriage)`` once, then applies
    R20 to R23 in plain Python.

    Args:
        text: the customer's message.
        model: a chat model that supports ``with_structured_output``.

    Returns:
        A ``TicketTriage`` with category, priority, language, order_id,
        summary and needs_human.
    """
    structured = model.with_structured_output(TicketTriage)
    # The fake model returns a zero-arg callable; a real model returns a
    # RunnableSequence that needs .invoke(text). Support both.
    try:
        draft: TicketTriage = structured()  # type: ignore[call-arg]
    except TypeError:
        draft = structured.invoke(text)  # type: ignore[attr-defined]
    return apply_priority_rules(draft, text)
