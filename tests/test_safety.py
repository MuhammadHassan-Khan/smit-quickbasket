"""mask_pii tests (R5): the personal-data labels used everywhere in the project."""

from __future__ import annotations

import pytest


@pytest.fixture()
def mask_pii():
    """Imported inside the fixture so the store tests run before safety.py exists."""
    from copilot.safety import mask_pii

    return mask_pii


def test_R5a_phone_label(mask_pii) -> None:
    assert mask_pii("Call 0300-1234567") == "Call [PHONE]"
    assert mask_pii("03001234567") == "[PHONE]"
    assert mask_pii("0300 123 4567") == "[PHONE]"  # spaces between groups are fine (R5)


def test_R5b_phone_formats_plus92(mask_pii) -> None:
    assert mask_pii("+92 300 1234567") == "[PHONE]"
    assert mask_pii("+923001234567") == "[PHONE]"
    assert mask_pii("+92-300-1234567") == "[PHONE]"
    assert mask_pii("+92 300 1234567 and +923001234567") == "[PHONE] and [PHONE]"


def test_R5c_cnic_label(mask_pii) -> None:
    assert mask_pii("CNIC 12345-1234567-1 please") == "CNIC [CNIC] please"


def test_R5d_card_label_both_groupings(mask_pii) -> None:
    assert mask_pii("4111 1111 1111 1111") == "[CARD]"
    assert mask_pii("4111-1111-1111-1111") == "[CARD]"
    assert mask_pii("4111111111111111") == "[CARD]"


def test_R5e_order_ids_and_prices_untouched(mask_pii) -> None:
    text = "Order QB-1001 costs 3020 rupees and F-102 was 260"
    assert mask_pii(text) == text
    assert mask_pii("Leave it with the guard at the gate.") == "Leave it with the guard at the gate."
