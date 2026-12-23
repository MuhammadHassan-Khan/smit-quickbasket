# Spec: Ticket triage (bonus)

- Feature: 04 Ticket triage (bonus rules R19 to R23)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff can run a separate command that reads one customer message and returns a fixed-shape triage: category, priority, language, order ID (or none), a one-line summary, and whether a human must handle it. Safety and legal words override the AI's priority and always need a human.

## 2. User stories
- As a staff member, I want one command that summarises a customer message into a ticket triage, so I can route it quickly.
- As a manager, I want the shape of the triage answer to always be the same (structured output), so I can process it reliably.
- As the store, I want safety words (fire, smoke, shock, ...) to force `urgent` priority and a human, and legal/complaint words (lawyer, police, social media, ...) to force at least `high` and a human (R21, R22).

## 3. Rules
- R19: One command reads one customer message and gives: category (R16), priority (R16), language (`english`, `urdu`, `roman_urdu`, `mixed`), order ID (or none), a one-line summary, and whether a human must handle it. The answer always has the same shape (structured output).
- R16: Categories: `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other`. Priorities: `low`, `normal`, `high`, `urgent`.
- R20: The order ID is always in the form `QB-1001`, or none. If the AI misses it but the message has one, use the one in the message.
- R21: Safety words make the priority `urgent` and need a human: fire, smoke, spark, sparks, shock, burn, burnt, poison, poisoning, vomit, vomiting, sick, hospital, aag, dhuan, dhuaan, bimar, bimaar, ulti (whole words, any capitals).
- R22: Legal or public complaint words make the priority at least `high` and need a human: lawyer, wakeel, court, police, legal, viral, social media, facebook, tiktok.
- R23: The summary is at most 120 characters.

## 4. Acceptance criteria
- R19-a: Given one customer message, when `triage_message` runs, then it calls `model.with_structured_output(TicketTriage)` exactly once and then `apply_priority_rules`.
- R19-b: Given a `TicketTriage`, when it is read, then it has exactly: `category`, `priority`, `language`, `order_id`, `summary`, `needs_human`.
- R20-a: Given a message with an order ID like `qb1001` where the AI returned none, when rules apply, then `order_id` is `QB-1001`.
- R20-b: Given a message with no order ID, then `order_id` is none.
- R21-a: Given a message with a safety word, when rules apply, then priority is `urgent` and `needs_human` is true.
- R21-b: Given safety words in any capitals, when rules apply, then priority is `urgent` and `needs_human` is true.
- R22-a: Given a message with a legal/complaint word, when rules apply, then priority is at least `high` (`high` or `urgent`) and `needs_human` is true.
- R23-a: Given a summary longer than 120 characters, when rules apply, then it is cut to at most 120 characters.
- R23-b: Given a summary of exactly 120 characters, when rules apply, then it stays unchanged.

## 5. Edge cases
- A message can have both safety and legal words: `urgent` wins.
- The AI returns a wrong category: rules do not change the category, only priority and `needs_human` (R20–R23).
- The order ID appears in odd forms (`QB 1001`, `#QB-1001`): normalise to `QB-1001` (R1).

## 6. Not included
- The AI model itself: tests use `tests/fakes.py`, never the real model.
- Persisting triage results.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Does triage save a ticket? | No, it only summarises; staff can call `create_ticket` separately if needed. |
| What language values? | `english`, `urdu`, `roman_urdu`, `mixed` exactly. |

## 8. Change log
- v1 (2026-12-23): first version
