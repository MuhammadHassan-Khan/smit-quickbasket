"""Ticket triage tests (bonus, rules R19 to R23). Tests never call the real
model; they use ``tests/fakes.py``.
"""

from __future__ import annotations

from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import FakeChatModel


def _draft(**overrides) -> TicketTriage:
    data = dict(
        category="order_status",
        priority="normal",
        language="english",
        order_id=None,
        summary="Customer has a question.",
        needs_human=False,
    )
    data.update(overrides)
    return TicketTriage(**data)


# --- R19: fixed shape ------------------------------------------------------

def test_R19b_triage_shape() -> None:
    """A TicketTriage has exactly category, priority, language, order_id,
    summary, needs_human (R19-b)."""
    t = _draft()
    assert set(t.model_dump()) == {
        "category",
        "priority",
        "language",
        "order_id",
        "summary",
        "needs_human",
    }


def test_R19a_triage_message_uses_structured_output_once() -> None:
    """triage_message calls with_structured_output once then the rules (R19-a)."""
    fake = FakeChatModel(
        structured_replies=[_draft(category="refund", priority="low", summary="x")]
    )
    result = triage_message("I want a refund for QB-1001", fake)
    assert fake.call_count == 1
    assert result.category == "refund"
    assert result.order_id == "QB-1001"


# --- R20: order ID ---------------------------------------------------------

def test_R20a_order_id_normalised_when_ai_misses_it() -> None:
    """If the AI missed the order ID but the message has one, use it (R20-a)."""
    result = apply_priority_rules(_draft(order_id=None), "qb1001 is late")
    assert result.order_id == "QB-1001"


def test_R20b_no_order_id_is_none() -> None:
    """A message with no order ID gives order_id none (R20-b)."""
    result = apply_priority_rules(_draft(order_id=None), "hello there")
    assert result.order_id is None


def test_R20c_order_id_kept_when_ai_got_it() -> None:
    """An order ID the AI found is kept (R20)."""
    result = apply_priority_rules(_draft(order_id="QB-1001"), "hello")
    assert result.order_id == "QB-1001"


# --- R21: safety words -----------------------------------------------------

def test_R21a_safety_word_makes_urgent_human() -> None:
    """A safety word makes priority urgent and needs_human true (R21-a)."""
    result = apply_priority_rules(_draft(), "the kettle gave a shock and smoke!")
    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21b_safety_word_any_capitals() -> None:
    """Safety words in any capitals still trigger urgent + human (R21-b)."""
    for word in ("FIRE", "Aag", "DHUAN", "Ulti"):
        result = apply_priority_rules(_draft(), f"there is {word} in the shop")
        assert result.priority == "urgent"
        assert result.needs_human is True


def test_R21c_whole_word_only() -> None:
    """Only whole words match (R21): 'burnt' matches, 'burning' does not."""
    assert apply_priority_rules(_draft(), "the food is burnt").priority == "urgent"
    assert apply_priority_rules(_draft(), "the food is burning").priority == "normal"


# --- R22: legal / complaint words ------------------------------------------

def test_R22a_legal_word_makes_high_human() -> None:
    """A legal word makes priority at least high and needs_human true (R22-a)."""
    result = apply_priority_rules(_draft(priority="low"), "I will call my lawyer")
    assert result.priority == "high"
    assert result.needs_human is True


def test_R22b_legal_word_stays_urgent() -> None:
    """A legal word never lowers an already-urgent priority (R22)."""
    result = apply_priority_rules(_draft(priority="urgent"), "fire and my lawyer")
    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R22c_social_media_word() -> None:
    """Social-media complaint words trigger high + human (R22)."""
    result = apply_priority_rules(_draft(), "I will post this on tiktok")
    assert result.priority == "high"
    assert result.needs_human is True


# --- R23: summary length ---------------------------------------------------

def test_R23a_summary_cut_to_120() -> None:
    """A summary longer than 120 characters is cut to at most 120 (R23-a)."""
    long_summary = "x" * 200
    result = apply_priority_rules(_draft(summary=long_summary), "hello")
    assert len(result.summary) == 120


def test_R23b_summary_of_120_kept() -> None:
    """A summary of exactly 120 characters stays unchanged (R23-b)."""
    summary = "x" * 120
    result = apply_priority_rules(_draft(summary=summary), "hello")
    assert result.summary == summary


# --- combined --------------------------------------------------------------

def test_R21_and_R22_together_urgent_wins() -> None:
    """Safety + legal words together: urgent wins, human needed."""
    result = apply_priority_rules(_draft(), "fire in the shop, I want a lawyer")
    assert result.priority == "urgent"
    assert result.needs_human is True
