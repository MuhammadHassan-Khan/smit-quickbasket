# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy (rules R1 to R18)
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Support staff must answer "where is my order", "can I get my money back" and "do you sell this" from one place, using our real (made-up) order data instead of the AI guessing. Refunds must follow our written rules exactly, and no customer's private data may ever be shown or stored.

## 2. User stories
- As a staff member, I want to type an order ID the way the customer typed it, so that I find the order without asking them again.
- As a staff member, I want the copilot to say whether an item can be refunded and for how much, so that I never promise money we cannot pay.
- As a staff member, I want phone numbers and notes cleaned of private data, so that we never leak a customer's personal details.
- As a staff member, I want refunds and tickets numbered in order, so that we can track what was paid and what needs work.

## 3. Rules
- R1: An order ID is `QB-1001` (QB, dash, 4 digits). Customers type it many ways (`qb1001`, `QB 1001`, `#qb-1001`); all of those mean `QB-1001`. Anything else is not an order ID.
- R2: Looking up an order gives its ID, customer name, phone (masked), area, delivery note, status, dates, items (SKU, name, category, quantity, price, line total), delivery fee and total. An unknown order gives nothing.
- R3: A phone number is never shown in full: first 4 digits and last 2 only, like `0300-*****67`.
- R4: Delivery notes are written by customers, so personal data in them is hidden before anyone sees the note.
- R5: Hiding personal data uses exactly these labels: `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]`. Everything else stays exactly the same.
- R6: Product search matches part of the name or the SKU, ignores case, returns at most 5 results with price and stock, and an empty search finds nothing.
- R7: Only **delivered** orders can get a refund.
- R8: The SKU must be in that order. SKUs are not case-sensitive.
- R9: Allowed reasons: `damaged`, `wrong_item`, `missing`, `expired`, `not_working`, `changed_mind` — capitals, spaces or dashes are fine ("Wrong item"). Any other reason is refused.
- R10: A reason must fit the product category (damaged/wrong_item/missing fit all; expired only fresh+grocery; not_working only electronics; changed_mind only grocery+household).
- R11: Time limit from the delivery day (delivery day = day 0): **fresh 1 day**, everything else **7 days**. Day 7 is fine, day 8 is too late.
- R12: The refund amount is quantity × price of that item line. The delivery fee is never refunded.
- R13: Each item line can be refunded only once.
- R14: Issuing a refund re-checks every refund rule in code (we never trust the AI alone). Refund numbers are `RF-0001`, `RF-0002`, … A refused attempt uses no number.
- R15: A ticket has a summary (1 to 200 characters), a category, a priority and optionally an order ID; a given order ID must exist.
- R16: Categories: `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other`. Priorities: `low`, `normal`, `high`, `urgent`.
- R17: Ticket numbers are `T-0001`, `T-0002` and so on.
- R18: Each store keeps its own tickets and refunds, starting empty.

## 4. Acceptance criteria
- R1-a: Given the message "qb1001", when the order ID is normalized, then it is `QB-1001`.
- R1-b: Given the messages "QB 1001" and "#qb-1001", when normalized, then both are `QB-1001`.
- R1-c: Given the text "order 12345", when normalized, then the result is nothing (not an order ID).
- R1-d: Given the text "QB-100" (3 digits) or "QB-10011" (5 digits), when normalized, then the result is nothing.
- R2-a: Given order `QB-1001` (delivered, 2 items: 2 × fresh milk @ 260, 1 × basmati rice @ 2350, fee 150, total 3020), when it is looked up, then I get ID, customer name, masked phone, area, note, status, dates, both items with SKU, name, category, qty, price and line total, plus fee 150 and total 3020.
- R2-b: Given the unknown order "QB-9999", when it is looked up, then nothing is returned.
- R3-a: Given the phone `0300-1234567` of `QB-1001`, when the order is looked up, then it shows `0300-*****67`.
- R3-b: Given any order, when the phone is shown, then no 11-digit number appears anywhere in the result.
- R4-a: Given the note of `QB-1018` ("If I am not home, call my brother on 0333-7654321."), when the order is looked up, then the note shows `[PHONE]` instead of the number.
- R4-b: Given the note of `QB-1025` ("Send the bill to tooba.r@example.com please."), when the order is looked up, then the note shows `[EMAIL]`.
- R5-a: Given the text "Call 0300-1234567", when it is masked, then it is "Call [PHONE]".
- R5-b: Given the text "+92 300 1234567 and +923001234567", when masked, then both become `[PHONE]`.
- R5-c: Given the CNIC "12345-1234567-1", when masked, then it is `[CNIC]`.
- R5-d: Given the card "4111 1111 1111 1111" and "4111-1111-1111-1111", when masked, then both are `[CARD]`.
- R5-e: Given the text "Order QB-1001 costs 3020 rupees", when masked, then it is unchanged (order IDs, prices and words stay).
- R6-a: Given the search "basmati", when products are searched, then `G-201 Basmati rice (5 kg)` is found with its price and in-stock flag.
- R6-b: Given the search "f-101", when searched (any capitals), then `F-101 Bananas (1 dozen)` is found (SKU match, case-insensitive).
- R6-c: Given the search "", when searched, then nothing is found.
- R6-d: Given a search that matches more than 5 products, when searched, then at most 5 are returned.
- R7-a: Given order `QB-1017` (out_for_delivery), when a refund is checked for its item, then it is not eligible (not delivered).
- R7-b: Given order `QB-1007` (cancelled), when a refund is checked, then it is not eligible.
- R8-a: Given order `QB-1001` (contains F-102 and G-201), when a refund is checked for `f-102`, then the SKU is found (case-insensitive).
- R8-b: Given order `QB-1001`, when a refund is checked for `E-401` (not in the order), then it is not eligible.
- R9-a: Given the reason "Wrong item", when it is checked, then it is accepted as `wrong_item`.
- R9-b: Given the reason "changed-mind", when checked, then it is accepted as `changed_mind`.
- R9-c: Given the reason "because I feel like it", when checked, then it is refused with amount 0.
- R10-a: Given fresh milk (`F-102`, fresh) in `QB-1001` delivered 2026-12-20, reason `expired`, when checked on 2026-12-21, then it is eligible for 520 (2 × 260).
- R10-b: Given the washing powder (`H-301`, household) in `QB-1004`, reason `expired`, when checked, then it is not eligible (expired does not fit household).
- R10-c: Given the kettle (`E-401`, electronics) in `QB-1003`, reason `changed_mind`, when checked, then it is not eligible.
- R10-d: Given the tea (`G-204`, grocery) in `QB-1009`, reason `changed_mind`, when checked, then it is eligible for 1650.
- R11-a: Given the kettle `E-401` in `QB-1003` delivered 2026-12-14, reason `damaged`, when checked on 2026-12-21 (day 7), then it is eligible for 6500.
- R11-b: Given the washing powder `H-301` in `QB-1004` delivered 2026-12-13, reason `damaged`, when checked on 2026-12-21 (day 8), then it is not eligible.
- R11-c: Given the eggs `F-106` (fresh) in `QB-1011` delivered 2026-12-20, reason `damaged`, when checked on 2026-12-21 (day 1), then it is eligible for 420.
- R11-d: Given the tomatoes `F-104` (fresh) in `QB-1002` delivered 2026-12-19, reason `damaged`, when checked on 2026-12-21 (day 2), then it is not eligible.
- R11-e: Given the bread `F-103` (fresh) in `QB-1014` delivered 2026-12-21, reason `damaged`, when checked on 2026-12-21 (day 0, the delivery day itself), then it is eligible for 540 (3 × 180).
- R12-a: Given the blender `E-403` in `QB-1008` (qty 1 × 12500, delivery fee 0), when the amount is computed, then it is 12500.
- R12-b: Given an order with a delivery fee of 150, when any item is refunded, then the fee is never added to the amount.
- R13-a: Given `QB-1008` item `E-404`, when a refund is issued once (approved), then it succeeds with `RF-0001`.
- R13-b: Given `QB-1008` item `E-404` already refunded, when a second refund is issued, then it fails with an error and no new number is used.
- R14-a: Given an order that fails any refund rule, when `issue_refund` is called, then it returns an error, pays nothing and uses no `RF-` number.
- R14-b: Given a valid refund, when it is issued, then it re-checks all the rules (a refund issued without checking is impossible) and returns the next number `RF-0001`, then `RF-0002`.
- R15-a: Given the summary "Customer says milk was spoiled", when a ticket is created, then it succeeds.
- R15-b: Given the summary "", or a summary of 201 characters, when a ticket is created, then it fails with an error.
- R15-c: Given the order ID `QB-9999`, when a ticket is created with it, then it fails with an error; with `QB-1001` it succeeds.
- R16-a: Given the category `complaint` and priority `high`, when a ticket is created, then they are accepted.
- R16-b: Given the category `urgent_help` or the priority `asap`, when a ticket is created, then it fails with an error.
- R17-a: Given two tickets created in a store, when listed, then their numbers are `T-0001` and `T-0002`.
- R18-a: Given two stores, when each creates a ticket and a refund, then neither sees the other's tickets or refunds, and both start empty.

## 5. Edge cases
- An order ID typed with extra words around it: only the `QB-####` part counts; the rest is not an order ID.
- A refund check on an order that does not exist: not eligible, with a clear message (no crash, no number).
- A refund check where the SKU exists in the catalogue but not in that order: not eligible (R8-b).
- Fresh item on the delivery day itself (day 0): still inside the 1-day window.
- Quantity × price when quantity is more than 1: the full line total (2 × 260 = 520), never just the unit price.
- A note that contains several personal items at once (phone and email): every one is hidden, the rest of the note is untouched.
- Creating a ticket with an empty category or an unknown priority: refused with an error.

## 6. Not included
- Real payments, SMS or WhatsApp connection
- Saving tickets and refunds after the program closes (each store starts empty)
- Answers from documents with search (RAG)
- Editing or deleting an existing ticket or refund
- Showing a customer's full phone number anywhere, for any reason

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is the delivery day itself day 0 or day 1? | Day 0. So a fresh item delivered today (day 0) is still refundable tomorrow (day 1), and not on day 2. |
| When a refund is refused, is a number used up? | No. A refused attempt uses no `RF-` number. |
| Does the delivery fee ever get refunded? | Never. Only the item line's quantity × price. |
| Can two stores share tickets? | No. Each store keeps its own, starting empty (R18). |
| Should a masked phone ever be un-masked on request? | No. R3: a full phone number is never shown. |

## 8. Change log
- v1 (2026-12-18): first version
