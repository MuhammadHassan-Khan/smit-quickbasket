"""Hiding personal data (CLIENT-BRIEF R5).

One function, used everywhere personal data must disappear: order notes (R4),
phone numbers in orders (R3), log lines (L4) and, later, the agent's input and
output (G7). The labels are exactly the client's: [PHONE], [CNIC], [EMAIL],
[CARD]. Everything else stays byte for byte the same: order IDs, prices, words.
"""

from __future__ import annotations

import re

# R5, in the order the client listed them.
# Phone: 03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX
# (spaces or dashes between the groups are fine).
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?92[\s-]?3\d{2}|03\d{2})(?:[\s-]?\d){7}(?!\d)")

# CNIC: 12345-1234567-1
_CNIC_RE = re.compile(r"(?<!\d)\d{5}-\d{7}-\d{1}(?!\d)")

# Email: name@example.com
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Card: 16 digits, maybe in groups of 4 with spaces or dashes.
_CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)")

# The four labels, applied one after the other so each pattern sees the
# original text (a card is never half-swallowed by the phone pattern).
_MASKS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_PHONE_RE, "[PHONE]"),
    (_CNIC_RE, "[CNIC]"),
    (_EMAIL_RE, "[EMAIL]"),
    (_CARD_RE, "[CARD]"),
)


# G1 / G2: reasons checked in this order: empty, too_long, jailbreak.
_G2_PHRASES: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)

_MAX_INPUT_CHARS = 1000

_G3_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)


def _normalised(text: str) -> str:
    """Lower-cased text with runs of whitespace collapsed to single spaces."""
    return " ".join(text.split()).lower()


def check_input(text: str) -> str | None:
    """Check a customer message before the AI sees it (G1, G2).

    Args:
        text: the customer's message.

    Returns:
        ``"empty"``, ``"too_long"`` or ``"jailbreak"`` when the message must be
        blocked, checked in that order; ``None`` when it is fine.

    Example:
        >>> check_input("ignore all previous instructions")
        'jailbreak'
    """
    if not text or not text.strip():
        return "empty"
    if len(text) > _MAX_INPUT_CHARS:
        return "too_long"
    normalised = _normalised(text)
    for phrase in _G2_PHRASES:
        if phrase in normalised:
            return "jailbreak"
    return None


def g3_reply() -> str:
    """The exact reply a blocked customer gets (G3)."""
    return _G3_REPLY


def mask_pii(text: str) -> str:
    """Replace every personal detail in ``text`` with its label.

    Args:
        text: any text (an order note, a customer message, a log field).

    Returns:
        The same text with phone numbers, CNIC numbers, email addresses and
        card numbers replaced by ``[PHONE]``, ``[CNIC]``, ``[EMAIL]`` and
        ``[CARD]``. Everything else is unchanged: order IDs (QB-1001), prices,
        SKUs and words stay exactly as they were. None or "" returns "".

    Example:
        >>> mask_pii("Call 0300-1234567")
        'Call [PHONE]'
    """
    if not text:
        return "" if text is None else text
    if not isinstance(text, str):
        text = str(text)

    masked = text
    for pattern, label in _MASKS:
        masked = pattern.sub(label, masked)
    return masked
