# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

## 1. Approach
Plain Python only, no AI in this feature. Two modules: one holds every business rule (`normalize_order_id` and the `Store` class reading `data/`), the other hides personal data (`mask_pii`). Each store instance carries its own tickets and refunds, so two stores never share state. Tests are written first, one per acceptance criterion, then the methods are built one task at a time. The date comes from the constructor (`today`), never from the system clock, so day 7 / day 8 are testable.

Middleware order and streaming do not apply here: this feature is a library the agent will call later.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/store.py | new | `normalize_order_id` (R1) and the `Store` class: get_order, find_products, check_refund, issue_refund, create_ticket, list_tickets, list_refunds (R2-R18) |
| copilot/safety.py | new | `mask_pii` (R5), the personal-data labels used by orders, logs and the agent |
| tests/test_store.py | new | one test per acceptance criterion of R1-R4, R6-R18 |
| tests/test_safety.py | new | the R5 masking criteria |
| specs/01-store-tools/spec.md | changed | Status: Checked -> Done when merged |

## 3. Data
Read from `data/orders.json` (25 orders) and `data/products.json` (20 products), never changed.
Order items are joined with the catalogue on `sku` so name and category come from the product.

```json
{
  "order_id": "QB-1001", "customer_name": "Ayesha Siddiqui",
  "phone": "0300-*****67", "area": "Gulshan-e-Iqbal", "note": "",
  "status": "delivered", "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
  "items": [{"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh",
             "qty": 2, "price": 260, "line_total": 520}],
  "delivery_fee": 150, "total": 3020
}
```

Per-store state (starts empty, one instance = one chat/store):
```json
tickets = [{"ticket_id": "T-0001", "summary": "...", "category": "refund",
            "priority": "high", "order_id": "QB-1001"}]
refunds = [{"refund_id": "RF-0001", "order_id": "QB-1008", "sku": "E-404",
            "reason": "damaged", "amount": 2400}]
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `normalize_order_id(text)` | text | `"QB-1001"` or `None` | R1 |
| `Store(data_dir="data", today=None)` | folder, date like `"2026-12-21"` (None = `store_today()`) | a store with its own empty tickets and refunds | R18 |
| `store.get_order(order_id)` | order ID in any form | the order dict (phone masked, note masked, items joined) or `None` | R2, R3, R4 |
| `store.find_products(query)` | text | at most 5 dicts: sku, name, category, price, in_stock | R6 |
| `store.check_refund(order_id, sku, reason)` | | `{"eligible": bool, "amount": int, "message": str}` | R7-R13 |
| `store.issue_refund(order_id, sku, reason)` | | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R13, R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15-R17 |
| `store.list_tickets()` / `store.list_refunds()` | | lists of dicts | R17, R18 |
| `mask_pii(text)` | text | text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R5 |

Rules used inside `check_refund` / `issue_refund` (plain Python):
| Rule | How |
|---|---|
| R7 | `status == "delivered"` |
| R8 | SKU matched case-insensitively **inside that order** |
| R9 | reason normalised to lower snake case, must be one of the 6 |
| R10 | reason x category matrix in a dict literal |
| R11 | `(today - delivered_on).days <= (1 if fresh else 7)`; day 0 = delivery day |
| R12 | `amount = qty * price`, delivery fee never included |
| R13 | refund exists for this order+SKU -> refuse the second one |
| R14 | `issue_refund` calls `check_refund` again before paying; number assigned only after success |

## 5. Screens
None in this feature (the terminal chat arrives in Feature 2). Checked by hand with the 6 calls in the assignment, Part 7:

| Call | Expected |
|---|---|
| `get_order("qb1001")` | QB-1001, delivered, total 3,020, phone `0300-*****67` |
| `get_order("QB-1018")` | the note shows `[PHONE]` |
| `check_refund("QB-1003", "E-401", "damaged")` | eligible, 6,500 (day 7) |
| `check_refund("QB-1004", "H-301", "damaged")` | not eligible (day 8) |
| `check_refund("QB-1002", "F-104", "damaged")` | not eligible (fresh, day 2) |
| `mask_pii("Call 0300-1234567")` | `Call [PHONE]` |

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_qb1001_normalizes | R1-a | tests/test_store.py |
| test_R1b_spaces_and_hash_normalize | R1-b | tests/test_store.py |
| test_R1c_plain_number_is_not_an_order_id | R1-c | tests/test_store.py |
| test_R1d_wrong_digit_count_is_not_an_order_id | R1-d | tests/test_store.py |
| test_R2a_get_order_returns_every_field | R2-a | tests/test_store.py |
| test_R2b_unknown_order_returns_nothing | R2-b | tests/test_store.py |
| test_R3a_phone_is_masked_like_0300_67 | R3-a | tests/test_store.py |
| test_R3b_full_phone_never_appears | R3-b | tests/test_store.py |
| test_R4a_qb1018_note_hides_the_phone | R4-a | tests/test_store.py |
| test_R4b_qb1025_note_hides_the_email | R4-b | tests/test_store.py |
| test_R5a_phone_label | R5-a | tests/test_safety.py |
| test_R5b_phone_formats_plus92 | R5-b | tests/test_safety.py |
| test_R5c_cnic_label | R5-c | tests/test_safety.py |
| test_R5d_card_label_both_groupings | R5-d | tests/test_safety.py |
| test_R5e_order_ids_and_prices_untouched | R5-e | tests/test_safety.py |
| test_R6a_search_by_name | R6-a | tests/test_store.py |
| test_R6b_search_by_sku_ignores_case | R6-b | tests/test_store.py |
| test_R6c_empty_search_finds_nothing | R6-c | tests/test_store.py |
| test_R6d_at_most_5_results | R6-d | tests/test_store.py |
| test_R7a_not_delivered_cannot_refund | R7-a | tests/test_store.py |
| test_R7b_cancelled_cannot_refund | R7-b | tests/test_store.py |
| test_R8a_sku_case_insensitive | R8-a | tests/test_store.py |
| test_R8b_sku_not_in_the_order | R8-b | tests/test_store.py |
| test_R9a_reason_with_capitals_and_space | R9-a | tests/test_store.py |
| test_R9b_reason_with_dash | R9-b | tests/test_store.py |
| test_R9c_unknown_reason_is_refused | R9-c | tests/test_store.py |
| test_R10a_expired_fits_fresh | R10-a | tests/test_store.py |
| test_R10b_expired_does_not_fit_household | R10-b | tests/test_store.py |
| test_R10c_changed_mind_does_not_fit_electronics | R10-c | tests/test_store.py |
| test_R10d_changed_mind_fits_grocery | R10-d | tests/test_store.py |
| test_R11a_day_7_is_allowed | R11-a | tests/test_store.py |
| test_R11b_day_8_is_too_late | R11-b | tests/test_store.py |
| test_R11c_fresh_day_1_is_allowed | R11-c | tests/test_store.py |
| test_R11d_fresh_day_2_is_too_late | R11-d | tests/test_store.py |
| test_R11e_fresh_day_0_is_allowed | R11-e | tests/test_store.py |
| test_R12a_amount_is_qty_times_price | R12-a | tests/test_store.py |
| test_R12b_delivery_fee_is_never_refunded | R12-b | tests/test_store.py |
| test_R13a_first_refund_of_a_line_works | R13-a | tests/test_store.py |
| test_R13b_second_refund_of_the_same_line_is_refused | R13-b | tests/test_store.py |
| test_R14a_failed_refund_uses_no_number | R14-a | tests/test_store.py |
| test_R14b_refund_numbers_are_consecutive | R14-b | tests/test_store.py |
| test_R15a_valid_ticket_is_created | R15-a | tests/test_store.py |
| test_R15b_bad_summary_is_refused | R15-b | tests/test_store.py |
| test_R15c_unknown_order_id_is_refused | R15-c | tests/test_store.py |
| test_R16a_known_category_and_priority | R16-a | tests/test_store.py |
| test_R16b_unknown_category_is_refused | R16-b | tests/test_store.py |
| test_R17a_ticket_numbers_count_up | R17-a | tests/test_store.py |
| test_R18a_two_stores_share_nothing | R18-a | tests/test_store.py |

## 7. Risks
- Date maths across months (2026-11-30 to 2026-12-01): compare whole days with `date` objects, never manual counting. Covered by R11 tests; a calendar-edge case is added if a delivery date near a month end appears.
- A masked phone that still contains 11 digits (masking too weak): R3-b and the hand check search the whole result for the full number.
- Refund reason written as `Wrong Item`, `wrong item` or `wrong-item`: normalise separators before comparing (R9-a, R9-b).
- Two stores sharing lists through a class attribute: keep the lists as instance attributes created in `__init__` (R18-a proves it).
- An item line refunded once per order but the same SKU in two different orders: the refund key is (order_id, sku), not the SKU alone.
