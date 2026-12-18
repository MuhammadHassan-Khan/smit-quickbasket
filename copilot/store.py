"""Store tools: orders, products, refunds and tickets (CLIENT-BRIEF R1 to R18).

Plain Python only. No AI, no model, no network: the agent calls these methods
and every money rule is checked here, whatever the model says (G10, R14).
"""

from __future__ import annotations

import re

# R1: an order ID is QB, a dash, and exactly 4 digits. The regex also accepts
# also accept "qb1001", "QB 1001" and "#qb-1001").
_ORDER_ID_RE = re.compile(r"qb[\s-]?(\d{4})(?!\d)", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Turn an order ID typed in any way into its real form, or None.

    Accepts "QB-1001", "qb1001", "QB 1001", "#qb-1001" and the ID inside a
    longer sentence. Anything else ("order 12345", "QB-100", "QB-10011")
    is not an order ID and returns None.

    Args:
        text: any customer message or fragment.

    Returns:
        "QB-1001" (QB, dash, 4 digits) or None.
    """
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.search(text)
    if match is None:
        return None
    return f"QB-{match.group(1)}"
