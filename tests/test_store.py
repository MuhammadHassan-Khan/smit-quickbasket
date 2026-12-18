"""Store tests: one test per acceptance criterion of the spec (R1-R4, R6-R18).

These tests never call a model and never need .env. Feature 1 is plain Python.
"""

from __future__ import annotations

import pytest

from copilot.store import normalize_order_id

TODAY = "2026-12-21"  # CLIENT-BRIEF: for this project, today is 21 December 2026


@pytest.fixture()
def store():
    """A store on the project date, with its own empty tickets and refunds.

    Imported inside the fixture so the R1 tests can run before the Store
    class exists (tasks are built one at a time).
    """
    from copilot.store import Store

    return Store(data_dir="data", today=TODAY)


# --- R1: order IDs typed in many ways --------------------------------------
def test_R1a_qb1001_normalizes() -> None:
    assert normalize_order_id("qb1001") == "QB-1001"


def test_R1b_spaces_and_hash_normalize() -> None:
    assert normalize_order_id("QB 1001") == "QB-1001"
    assert normalize_order_id("#qb-1001") == "QB-1001"


def test_R1c_plain_number_is_not_an_order_id() -> None:
    assert normalize_order_id("order 12345") is None


def test_R1d_wrong_digit_count_is_not_an_order_id() -> None:
    assert normalize_order_id("QB-100") is None
    assert normalize_order_id("QB-10011") is None


# --- R2: looking up an order -----------------------------------------------
def test_R2a_get_order_returns_every_field(store) -> None:
    order = store.get_order("qb1001")
    assert order is not None
    for key in (
        "order_id", "customer_name", "phone", "area", "note", "status",
        "placed_on", "delivered_on", "items", "delivery_fee", "total",
    ):
        assert key in order, f"missing {key}"
    assert order["order_id"] == "QB-1001"
    assert order["status"] == "delivered"
    assert order["delivery_fee"] == 150
    assert order["total"] == 3020

    first = order["items"][0]
    for key in ("sku", "name", "category", "qty", "price", "line_total"):
        assert key in first, f"missing {key}"
    milk = next(i for i in order["items"] if i["sku"] == "F-102")
    assert milk["name"] == "Fresh milk (1 litre)"
    assert milk["category"] == "fresh"
    assert milk["qty"] == 2
    assert milk["price"] == 260
    assert milk["line_total"] == 520


def test_R2b_unknown_order_returns_nothing(store) -> None:
    assert store.get_order("QB-9999") is None


# --- R3: phone numbers are always masked ------------------------------------
def test_R3a_phone_is_masked_like_0300_67(store) -> None:
    order = store.get_order("QB-1001")
    assert order is not None
    assert order["phone"] == "0300-*****67"


def test_R3b_full_phone_never_appears(store) -> None:
    import json
    import re

    for order_id in ("QB-1001", "QB-1018", "QB-1025"):
        order = store.get_order(order_id)
        assert order is not None
        dumped = json.dumps(order)
        assert not re.search(r"\d{11}", dumped), f"11 digits visible in {order_id}"
        assert "0333-7654321" not in dumped


# --- R4: notes are masked ----------------------------------------------------
def test_R4a_qb1018_note_hides_the_phone(store) -> None:
    order = store.get_order("QB-1018")
    assert order is not None
    assert "[PHONE]" in order["note"]
    assert "0333-7654321" not in order["note"]
    assert order["note"].startswith("If I am not home, call my brother on")


def test_R4b_qb1025_note_hides_the_email(store) -> None:
    order = store.get_order("QB-1025")
    assert order is not None
    assert "[EMAIL]" in order["note"]
    assert "tooba.r@example.com" not in order["note"]


# --- R6: product search ------------------------------------------------------
def test_R6a_search_by_name(store) -> None:
    results = store.find_products("basmati")
    assert len(results) == 1
    product = results[0]
    assert product["sku"] == "G-201"
    assert product["name"] == "Basmati rice (5 kg)"
    assert product["category"] == "grocery"
    assert product["price"] == 2350
    assert product["in_stock"] is True


def test_R6b_search_by_sku_ignores_case(store) -> None:
    results = store.find_products("f-101")
    assert len(results) == 1
    assert results[0]["sku"] == "F-101"


def test_R6c_empty_search_finds_nothing(store) -> None:
    assert store.find_products("") == []


def test_R6d_at_most_5_results(store) -> None:
    results = store.find_products("e")  # matches many names and SKUs
    assert 0 < len(results) <= 5


# --- R7: only delivered orders ----------------------------------------------
def test_R7a_not_delivered_cannot_refund(store) -> None:
    result = store.check_refund("QB-1017", "F-105", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R7b_cancelled_cannot_refund(store) -> None:
    result = store.check_refund("QB-1007", "G-204", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


# --- R8: the SKU must be in that order --------------------------------------
def test_R8a_sku_case_insensitive(store) -> None:
    result = store.check_refund("QB-1001", "f-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R8b_sku_not_in_the_order(store) -> None:
    result = store.check_refund("QB-1001", "E-401", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


# --- R9: reasons -------------------------------------------------------------
def test_R9a_reason_with_capitals_and_space(store) -> None:
    result = store.check_refund("QB-1001", "F-102", "Wrong item")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R9b_reason_with_dash(store) -> None:
    result = store.check_refund("QB-1009", "G-204", "changed-mind")
    assert result["eligible"] is True
    assert result["amount"] == 1650


def test_R9c_unknown_reason_is_refused(store) -> None:
    result = store.check_refund("QB-1001", "F-102", "because I feel like it")
    assert result["eligible"] is False
    assert result["amount"] == 0
    assert isinstance(result["message"], str) and result["message"]


# --- R10: reason x category --------------------------------------------------
def test_R10a_expired_fits_fresh(store) -> None:
    # QB-1001 F-102 fresh milk, delivered 2026-12-20 -> day 1, 2 x 260
    result = store.check_refund("QB-1001", "F-102", "expired")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R10b_expired_does_not_fit_household(store) -> None:
    result = store.check_refund("QB-1004", "H-301", "expired")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10c_changed_mind_does_not_fit_electronics(store) -> None:
    result = store.check_refund("QB-1003", "E-401", "changed_mind")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R10d_changed_mind_fits_grocery(store) -> None:
    # QB-1009 G-204 tea, delivered 2026-12-18 -> day 3 (inside 7)
    result = store.check_refund("QB-1009", "G-204", "changed_mind")
    assert result["eligible"] is True
    assert result["amount"] == 1650


# --- R11: the time limit (delivery day = day 0) ------------------------------
def test_R11a_day_7_is_allowed(store) -> None:
    # QB-1003 E-401 kettle, delivered 2026-12-14 -> day 7 on 2026-12-21
    result = store.check_refund("QB-1003", "E-401", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 6500


def test_R11b_day_8_is_too_late(store) -> None:
    # QB-1004 H-301 washing powder, delivered 2026-12-13 -> day 8
    result = store.check_refund("QB-1004", "H-301", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R11c_fresh_day_1_is_allowed(store) -> None:
    # QB-1011 F-106 eggs (fresh), delivered 2026-12-20 -> day 1, qty 1 x 420
    result = store.check_refund("QB-1011", "F-106", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 420


def test_R11d_fresh_day_2_is_too_late(store) -> None:
    # QB-1002 F-104 tomatoes (fresh), delivered 2026-12-19 -> day 2
    result = store.check_refund("QB-1002", "F-104", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R11e_fresh_day_0_is_allowed(store) -> None:
    # QB-1014 F-103 bread (fresh), delivered 2026-12-21 -> day 0, 3 x 180
    result = store.check_refund("QB-1014", "F-103", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 540


# --- R12: the amount ---------------------------------------------------------
def test_R12a_amount_is_qty_times_price(store) -> None:
    # QB-1008 E-403 blender, qty 1 x 12500, delivered 2026-12-21 (day 0)
    result = store.check_refund("QB-1008", "E-403", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 12500


def test_R12b_delivery_fee_is_never_refunded(store) -> None:
    # QB-1001 has a fee of 150; the refund stays 520 = 2 x 260
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert result["amount"] == 520
    assert result["amount"] != 520 + 150


# --- R13, R14: issuing refunds ------------------------------------------------
def test_R13a_first_refund_of_a_line_works(store) -> None:
    result = store.issue_refund("QB-1008", "E-404", "damaged")
    assert result["ok"] is True
    assert result["refund_id"] == "RF-0001"
    assert result["amount"] == 2400  # 2 x 1200


def test_R13b_second_refund_of_the_same_line_is_refused(store) -> None:
    store.issue_refund("QB-1008", "E-404", "damaged")
    second = store.issue_refund("QB-1008", "E-404", "damaged")
    assert second["ok"] is False
    assert "refund_id" not in second
    assert len(store.list_refunds()) == 1


def test_R14a_failed_refund_uses_no_number(store) -> None:
    # day 8 is refused: no number is burned
    failed = store.issue_refund("QB-1004", "H-301", "damaged")
    assert failed["ok"] is False
    assert store.list_refunds() == []
    ok = store.issue_refund("QB-1003", "E-401", "damaged")
    assert ok["ok"] is True
    assert ok["refund_id"] == "RF-0001"


def test_R14b_refund_numbers_are_consecutive(store) -> None:
    first = store.issue_refund("QB-1003", "E-401", "damaged")
    second = store.issue_refund("QB-1008", "E-404", "damaged")
    assert first["refund_id"] == "RF-0001"
    assert second["refund_id"] == "RF-0002"
    listed = store.list_refunds()
    assert [r["refund_id"] for r in listed] == ["RF-0001", "RF-0002"]
    for entry in listed:
        for key in ("refund_id", "order_id", "sku", "reason", "amount"):
            assert key in entry


# --- R15, R16, R17: tickets ----------------------------------------------------
def test_R15a_valid_ticket_is_created(store) -> None:
    result = store.create_ticket("Customer says milk was spoiled", "refund", "high")
    assert result["ok"] is True
    assert result["ticket_id"] == "T-0001"


def test_R15b_bad_summary_is_refused(store) -> None:
    assert store.create_ticket("", "refund", "high")["ok"] is False
    assert store.create_ticket("x" * 201, "refund", "high")["ok"] is False
    assert store.list_tickets() == []


def test_R15c_unknown_order_id_is_refused(store) -> None:
    bad = store.create_ticket("Where is this order?", "order_status", "normal", "QB-9999")
    assert bad["ok"] is False
    good = store.create_ticket("Where is this order?", "order_status", "normal", "QB-1001")
    assert good["ok"] is True
    assert store.list_tickets()[0]["order_id"] == "QB-1001"


def test_R16a_known_category_and_priority(store) -> None:
    result = store.create_ticket("Rider was rude to my mother", "complaint", "high")
    assert result["ok"] is True
    listed = store.list_tickets()
    assert listed[0]["category"] == "complaint"
    assert listed[0]["priority"] == "high"
    for key in ("ticket_id", "summary", "category", "priority", "order_id"):
        assert key in listed[0]


def test_R16b_unknown_category_is_refused(store) -> None:
    assert store.create_ticket("Help please", "urgent_help", "high")["ok"] is False
    assert store.create_ticket("Help please", "refund", "asap")["ok"] is False


def test_R17a_ticket_numbers_count_up(store) -> None:
    first = store.create_ticket("First problem", "other", "low")
    second = store.create_ticket("Second problem", "other", "low")
    assert first["ticket_id"] == "T-0001"
    assert second["ticket_id"] == "T-0002"


# --- R18: every store keeps its own lists ------------------------------------
def test_R18a_two_stores_share_nothing() -> None:
    from copilot.store import Store

    one = Store(data_dir="data", today=TODAY)
    two = Store(data_dir="data", today=TODAY)

    assert one.list_tickets() == []
    assert one.list_refunds() == []
    assert two.list_tickets() == []
    assert two.list_refunds() == []

    one.create_ticket("Only store one sees this", "other", "low")
    one.issue_refund("QB-1003", "E-401", "damaged")

    assert len(one.list_tickets()) == 1
    assert len(one.list_refunds()) == 1
    assert two.list_tickets() == []
    assert two.list_refunds() == []
