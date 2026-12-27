"""Store tools: orders, products, refunds and tickets (CLIENT-BRIEF R1 to R18).

Plain Python only. No AI, no model, no network: the agent calls these methods
and every money rule is checked here, whatever the model says (G10, R14).
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

# R1: an order ID is QB, a dash, and exactly 4 digits. The regex also accepts
# "qb1001", "QB 1001" and "#qb-1001".
_ORDER_ID_RE = re.compile(r"qb[\s-]?(\d{4})(?!\d)", re.IGNORECASE)

# R3: never a full phone number: first 4 digits, stars, then the last 2.
_PHONE_FIRST = 4
_PHONE_LAST = 2


# R9: the six refund reasons. Customers write "Wrong item", "wrong-item",
# "WRONG_ITEM": capitals, spaces and dashes all become "_".
_REASONS: frozenset[str] = frozenset(
    {"damaged", "wrong_item", "missing", "expired", "not_working", "changed_mind"}
)
_REASON_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\s-]+"), "_"),   # "wrong item" / "wrong-item" -> "wrong_item"
    (re.compile(r"_+"), "_"),       # tidy doubled underscores
)

# R10: which reasons fit which category. Anything missing is refused.
_REASON_CATEGORY_OK: dict[str, frozenset[str]] = {
    "damaged": frozenset({"fresh", "grocery", "household", "electronics"}),
    "wrong_item": frozenset({"fresh", "grocery", "household", "electronics"}),
    "missing": frozenset({"fresh", "grocery", "household", "electronics"}),
    "expired": frozenset({"fresh", "grocery"}),
    "not_working": frozenset({"electronics"}),
    "changed_mind": frozenset({"grocery", "household"}),
}

# R11: how many days after delivery a refund is still possible.
# The delivery day is day 0: fresh items have 1 day, everything else 7.
# Day 7 is fine, day 8 is too late.
_REFUND_DAYS: dict[str, int] = {"fresh": 1, "grocery": 7, "household": 7, "electronics": 7}
_DEFAULT_REFUND_DAYS = 7

# R15, R16: what a ticket may contain.
_TICKET_CATEGORIES: frozenset[str] = frozenset(
    {"order_status", "refund", "delivery_problem", "product_question", "complaint", "other"}
)
_TICKET_PRIORITIES: frozenset[str] = frozenset({"low", "normal", "high", "urgent"})
_SUMMARY_MIN, _SUMMARY_MAX = 1, 200


def _normalize_reason(reason: str) -> str:
    """R9: "Wrong item", "changed-mind" and "not_working" all become one form."""
    text = str(reason or "").strip().lower()
    for pattern, replacement in _REASON_FIXES:
        text = pattern.sub(replacement, text)
    return text.strip("_")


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


def _mask_phone(phone: str) -> str:
    """R3: keep the first 4 and the last 2 digits, hide the middle.

    "0300-1234567" -> "0300-*****67".
    """
    if len(phone) <= _PHONE_FIRST + _PHONE_LAST:
        return "[PHONE]"
    head = phone[:_PHONE_FIRST]
    tail = phone[-_PHONE_LAST:]
    return f"{head}-{'*' * 5}{tail}"


class Store:
    """One store: its own order data, its own tickets and its own refunds (R18).

    Args:
        data_dir: folder holding orders.json, products.json and policies.md.
        today: the store's date as text, like "2026-12-21".
            None means store_today() from the settings.
        db_path: SQLite file that keeps paid refunds across restarts (X3).
            None keeps them in memory only, exactly like Phase 1.
    """

    def __init__(
        self, data_dir: str = "data", today: str | None = None, db_path: str | Path | None = None
    ) -> None:
        self.today: str = today if today is not None else store_today()
        self.data_dir: str = data_dir  # so the agent can find policies.md (R25)
        base = Path(data_dir)

        orders = json.loads((base / "orders.json").read_text(encoding="utf-8"))
        products = json.loads((base / "products.json").read_text(encoding="utf-8"))

        # The catalogue is indexed by upper-case SKU so R8 (SKUs are not
        # case-sensitive) works the same way everywhere.
        self._products: dict[str, dict[str, Any]] = {
            product["sku"].upper(): product for product in products
        }
        self._orders: dict[str, dict[str, Any]] = {
            order["order_id"]: order for order in orders
        }

        # R18: instance attributes, never class attributes: two stores share nothing.
        self._tickets: list[dict[str, Any]] = []
        self._refunds: list[dict[str, Any]] = []
        self._ticket_seq = 0
        self._refund_seq = 0

        # X3: with a database file the paid refunds live there, so a restart
        # still shows them. Without it nothing changes from Phase 1.
        self._refunds_db: sqlite3.Connection | None = None
        if db_path is not None:
            if str(db_path) != ":memory:":
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self._refunds_db = sqlite3.connect(str(db_path), check_same_thread=False)
            self._refunds_db.execute(
                "CREATE TABLE IF NOT EXISTS refunds ("
                "refund_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, "
                "sku TEXT NOT NULL, reason TEXT NOT NULL, amount INTEGER NOT NULL)"
            )
            rows = self._refunds_db.execute(
                "SELECT refund_id, order_id, sku, reason, amount FROM refunds ORDER BY refund_id"
            ).fetchall()
            for refund_id, order_id, sku, reason, amount in rows:
                self._refunds.append(
                    {"refund_id": refund_id, "order_id": order_id, "sku": sku, "reason": reason, "amount": amount}
                )
            self._refund_seq = int(rows[-1][0].split("-")[1]) if rows else 0

    # --- R2, R3, R4: looking up an order ------------------------------------
    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Return the order in the shape staff need, or None if it does not exist.

        Accepts the ID in any form ("qb1001", "QB 1001", "#qb-1001"). The phone
        is masked (R3) and the customer's note is masked (R4) before anyone sees
        it. Each item carries its name, category and line total from the
        catalogue.

        Args:
            order_id: the order ID, in any form the customer typed it.

        Returns:
            A dict with order_id, customer_name, phone (masked), area, note
            (masked), status, placed_on, delivered_on, items (sku, name,
            category, qty, price, line_total), delivery_fee and total;
            None when the order is unknown.
        """
        key = normalize_order_id(order_id)
        if key is None or key not in self._orders:
            return None

        raw = self._orders[key]
        items: list[dict[str, Any]] = []
        for line in raw["items"]:
            product = self._products.get(line["sku"].upper(), {})
            items.append(
                {
                    "sku": line["sku"],
                    "name": product.get("name", ""),
                    "category": product.get("category", ""),
                    "qty": line["qty"],
                    "price": line["price"],
                    "line_total": line["qty"] * line["price"],
                }
            )

        return {
            "order_id": raw["order_id"],
            "customer_name": raw["customer_name"],
            "phone": _mask_phone(raw["phone"]),
            "area": raw["area"],
            "note": mask_pii(raw["note"]),
            "status": raw["status"],
            "placed_on": raw["placed_on"],
            "delivered_on": raw["delivered_on"],
            "items": items,
            "delivery_fee": raw["delivery_fee"],
            "total": raw["total"],
        }

    # --- R6: product search ---------------------------------------------------
    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find products by part of the name or the SKU, ignoring case.

        Args:
            query: part of a product name ("basmati") or a SKU ("f-101").
                An empty search finds nothing.

        Returns:
            At most 5 dicts with sku, name, category, price and in_stock,
            in catalogue order.
        """
        if not query or not str(query).strip():
            return []

        needle = str(query).strip().lower()
        found: list[dict[str, Any]] = []
        for product in self._products.values():
            if needle in product["name"].lower() or needle in product["sku"].lower():
                found.append(
                    {
                        "sku": product["sku"],
                        "name": product["name"],
                        "category": product["category"],
                        "price": product["price"],
                        "in_stock": product["in_stock"],
                    }
                )
            if len(found) >= 5:
                break
        return found

    # --- R7 to R13: can this item line be refunded, and for how much? ----------
    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Say whether one item line can be refunded, and for how much.

        Checks, in order: the order exists (R2), it was delivered (R7), the SKU
        is in that order, ignoring case (R8), the reason is one of the six and
        fits the product's category (R9, R10).

        Args:
            order_id: the order, in any form the customer typed it.
            sku: the item line, in any case.
            reason: damaged, wrong_item, missing, expired, not_working or
                changed_mind. Capitals, spaces or dashes are fine.

        Returns:
            {"eligible": bool, "amount": int, "message": str}; amount is 0
            whenever it is not eligible.
        """
        key = normalize_order_id(order_id)
        if key is None or key not in self._orders:
            return {
                "eligible": False,
                "amount": 0,
                "message": "I could not find that order.",
            }

        order = self._orders[key]

        # R7: only delivered orders can get a refund.
        if order["status"] != "delivered":
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Order {key} is {order['status']}, not delivered, so it cannot be refunded.",
            }

        # R8: the SKU must be in that order (case-insensitive).
        line = next(
            (item for item in order["items"] if item["sku"].upper() == str(sku or "").upper()),
            None,
        )
        if line is None:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Item {sku} is not part of order {key}.",
            }

        # R9: the reason must be one of the six.
        clean_reason = _normalize_reason(reason)
        if clean_reason not in _REASONS:
            return {
                "eligible": False,
                "amount": 0,
                "message": "Sorry, that reason is not one we refund. We refund: damaged, "
                "wrong item, missing, expired, not working or changed mind.",
            }

        # R10: the reason must fit the product's category.
        product = self._products.get(line["sku"].upper(), {})
        category = product.get("category", "")
        if category not in _REASON_CATEGORY_OK.get(clean_reason, frozenset()):
            return {
                "eligible": False,
                "amount": 0,
                "message": f"'{clean_reason.replace('_', ' ')}' does not apply to {category} items.",
            }

        # R11: the time limit, counted from the delivery day (that day is day 0).
        delivered_on = order.get("delivered_on")
        if not delivered_on:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Order {key} has not been delivered yet, so it cannot be refunded.",
            }
        days_since = (date.fromisoformat(self.today) - date.fromisoformat(delivered_on)).days
        limit_days = _REFUND_DAYS.get(category, _DEFAULT_REFUND_DAYS)
        if days_since > limit_days:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Too late: {category} items can be refunded within {limit_days} day(s) "
                f"of delivery. It has been {days_since} day(s).",
            }

        # R12: the amount is quantity x price. The delivery fee is never refunded.
        amount = line["qty"] * line["price"]
        return {
            "eligible": True,
            "amount": amount,
            "message": f"Eligible: Rs {amount} for this item line (the delivery fee is not refunded).",
        }

    # --- R13, R14: paying a refund -------------------------------------------
    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Pay a refund for one item line. Every rule is checked again first (R14).

        We never trust the AI alone: this method runs the full eligibility check
        (R7 to R13) before any money moves, whatever the model said.

        Args:
            order_id: the order, in any form.
            sku: the item line, in any case.
            reason: one of the six refund reasons.

        Returns:
            {"ok": True, "refund_id": "RF-0001", "amount": int} on success, or
            {"ok": False, "error": str} when a rule refuses it. A refused attempt
            uses no refund number (R14).
        """
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}

        key = normalize_order_id(order_id)
        assert key is not None  # check_refund already found the order
        sku_up = str(sku).upper()

        # R13: each item line can be refunded only once.
        if any(r["order_id"] == key and r["sku"].upper() == sku_up for r in self._refunds):
            return {
                "ok": False,
                "error": f"Item {sku_up} in order {key} has already been refunded.",
            }

        # R14: the number is used only after every rule has passed.
        self._refund_seq += 1
        refund = {
            "refund_id": f"RF-{self._refund_seq:04d}",
            "order_id": key,
            "sku": sku_up,
            "reason": _normalize_reason(reason),
            "amount": check["amount"],
        }
        self._refunds.append(refund)
        if self._refunds_db is not None:
            self._refunds_db.execute(
                "INSERT INTO refunds (refund_id, order_id, sku, reason, amount) VALUES (?,?,?,?,?)",
                (refund["refund_id"], refund["order_id"], refund["sku"], refund["reason"], refund["amount"]),
            )
            self._refunds_db.commit()
        return {"ok": True, "refund_id": refund["refund_id"], "amount": refund["amount"]}

    def list_refunds(self) -> list[dict[str, Any]]:
        """Every refund this store has paid, in order (R17, R18)."""
        return [dict(refund) for refund in self._refunds]

    # --- R15 to R17: tickets ---------------------------------------------------
    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a ticket for the staff, when the copilot cannot solve a problem.

        Args:
            summary: 1 to 200 characters describing the problem.
            category: one of the six categories (R16).
            priority: low, normal, high or urgent (R16).
            order_id: optional; if given, the order must exist (R15).

        Returns:
            {"ok": True, "ticket_id": "T-0001"} or {"ok": False, "error": str}.
        """
        text = str(summary or "").strip()
        if not (_SUMMARY_MIN <= len(text) <= _SUMMARY_MAX):
            return {
                "ok": False,
                "error": f"A ticket needs a summary of 1 to {_SUMMARY_MAX} characters.",
            }

        if category not in _TICKET_CATEGORIES:
            return {
                "ok": False,
                "error": f"Unknown category {category!r}. Use one of: "
                + ", ".join(sorted(_TICKET_CATEGORIES)),
            }

        if priority not in _TICKET_PRIORITIES:
            return {
                "ok": False,
                "error": f"Unknown priority {priority!r}. Use one of: "
                + ", ".join(sorted(_TICKET_PRIORITIES)),
            }

        clean_order_id: str | None = None
        if order_id:
            clean_order_id = normalize_order_id(order_id)
            if clean_order_id is None or clean_order_id not in self._orders:
                return {"ok": False, "error": f"I could not find order {order_id!r}."}

        self._ticket_seq += 1
        ticket = {
            "ticket_id": f"T-{self._ticket_seq:04d}",
            "summary": text,
            "category": category,
            "priority": priority,
            "order_id": clean_order_id,
        }
        self._tickets.append(ticket)
        return {"ok": True, "ticket_id": ticket["ticket_id"]}

    def list_tickets(self) -> list[dict[str, Any]]:
        """Every ticket this store has created, in order (R17, R18)."""
        return [dict(ticket) for ticket in self._tickets]
