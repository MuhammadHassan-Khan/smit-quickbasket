# Spec: Tickets, handover and staff desk

- Feature: 06 Tickets, handover and staff desk
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Every customer problem that needs a human becomes a ticket with the right reason, category and priority, and stays there — across restarts. Hand-overs happen by themselves: safety, legal and "talk to a person" messages create a ticket before the assistant even answers, a refund over Rs 1,000 never pays itself but becomes a refund ticket, and our staff work the queue from the terminal (list, open, reply, change status, approve or reject a refund). Customers see only their own tickets and can never move them.

## 2. User stories
- As a customer with a problem the assistant cannot solve, I get a ticket number, its status and a "replies within 24 hours" promise — not silence.
- As a customer asking for a real person, I get one ticket number even if I ask twice.
- As a customer requesting a refund over Rs 1,000, nothing is paid without a person checking it — and I am told so clearly.
- As staff, I see open tickets urgent first, then oldest first, and can work one from my terminal.
- As staff approving a refund, every refund rule runs again; if the item no longer qualifies, no money moves and I see why.
- As the client, I want tickets and refunds in one SQLite file named in the settings, so a restart loses nothing (T1, X3).

## 3. Rules
### Tickets in SQLite
- T1: Tickets and refunds are saved in a SQLite database file named in the settings.
- T2: A ticket has: number (`T-0001`), customer ID, order ID (optional), category (R16), priority (R16), status, reason, summary (1 to 200 characters), a short chat summary with personal data hidden (at most 500 characters), created and updated times, staff reply and internal note. A refund ticket also has the SKU and the amount.
- T3: Statuses and allowed changes:

  | From | Can change to |
  |---|---|
  | `open` | `in_progress`, `waiting_on_customer`, `resolved` |
  | `in_progress` | `waiting_on_customer`, `resolved` |
  | `waiting_on_customer` | `in_progress`, `resolved` |
  | `resolved` | `closed`, `in_progress` |
  | `closed` | nothing (final) |

### When the assistant hands over to our team
- T4: A ticket is created, with this reason and priority, when:

  | Reason | When | Priority |
  |---|---|---|
  | `not_found` | The help center says "not found" and the customer still needs an answer | normal |
  | `asked_for_human` | The customer asks for a person (T5) | normal |
  | `refund_review` | A refund over Rs 1,000 passes every rule (T8) | high |
  | `safety` | The message has a safety word (R21) | urgent |
  | `legal` | The message has a legal or public complaint word (R22) | high |
  | `chat_flagged` | 3 blocked messages in one chat (G4) | high |
  | `tool_error` | A tool or the help center broke (A11) | normal |

- T5: Asking for a person means the message contains any of these (any capitals, extra spaces are fine): human · real person · talk to someone · talk to a person · customer care · manager · agent se baat · insaan se baat · kisi se baat · banday se baat.
- T6: Every new ticket is triaged (R19 to R23): category, priority, language, order ID, summary, needs a human. The higher priority of T4 and triage is kept.
- T7: A customer has at most one open ticket per order (or per reason, when there is no order). A second handover about the same thing adds a note to that ticket and gives the same ticket number.

### Refunds for customers
- T8: `request_refund` checks every refund rule (R7 to R13) on the customer's own order:
  - not eligible: refused with the reason, nothing is created;
  - eligible and **Rs 1,000 or less**: paid at once, with a refund number (R14);
  - eligible and **over Rs 1,000**: nothing is paid; a refund ticket (reason `refund_review`) is created for staff.

### What the customer sees
- T9: When a ticket is created, the reply gives its number and status, and says our team replies within 24 hours.
- T10: Customers can see their own tickets (number, status, summary, staff reply). Never internal notes, never other customers' tickets.

### Staff desk (terminal)
- T11: Our staff can, from the terminal:
  - list open tickets, urgent first, then oldest first;
  - open one ticket with all its details;
  - reply to a ticket (status becomes `waiting_on_customer`);
  - change a ticket's status (T3);
  - approve or reject (with a reason) a refund ticket. Approving checks every refund rule again (R14) before paying. If the item is no longer eligible, nothing is paid and the reason is shown.
- T12: New log events: `ticket_created`, `ticket_updated`, `escalated` (with the reason), `refund_paid`, `refund_ticket`.
- T13: Customers can never approve refunds or change a ticket status.

### Extras from the brief
- X3: Refunds are saved in the same SQLite database as the tickets, so a restart still shows what was paid.
- X4: If triage fails (the model cannot answer), the ticket is still created with its reason's defaults — a ticket is never lost because of triage.

## 4. Acceptance criteria
- T1-a: Given the settings' database file, when a ticket and a refund are saved and everything is opened again from the same file, then both are still there with their fields (T2) intact.
- T2-a: Given a new ticket, when it is fetched, then it carries every field of T2 (number `T-0001`, customer, optional order, category, priority, status, reason, summary 1–200, chat summary ≤500, created/updated, staff reply, internal note); a refund ticket also carries SKU and amount.
- T3-a: Given a ticket in status `open`, when staff set `in_progress` then it is accepted; when they set `closed` directly it is refused with an error; a `closed` ticket refuses every change; an unknown ticket number is refused.
- T4-a: Given the messages "I want to talk to a real person", "The kettle gave a shock and smoke came out" and "I will take this to court", when the backend receives each one, then a ticket is created **before** the assistant answers with reason/priority `asked_for_human`/normal, `safety`/urgent and `legal`/high.
- T4-b: Given a hand-over message where the model also calls `create_ticket`, when the answer comes back, then the customer sees exactly **one** ticket — the hand-over's number (T7 gives the same number, the model's summary becomes a note) — never two open tickets for one message.
- T5-a: Given each phrase of T5 written with capitals or extra spaces (and the word "humanity"), when hand-over detection runs, then every real phrase matches and "humanity" does not.
- T6-a: Given a triaged ticket whose model suggests priority `low` for a safety message, when the ticket is created, then the kept priority is `urgent` (the higher of T4 and triage), with category and summary from triage.
- T6-b: Given a model that fails during triage (X4), when a ticket is created, then it exists anyway with the reason's defaults (category `other`, the reason's priority).
- T7-a: Given one customer's open ticket for an issue, when they hand over the same issue again, then the answer is the **same** ticket number with `existing: true` and a note was added; a different order or reason gives a new number.
- T8-a: Given the customer's own delivered order with an item of Rs 520, when `request_refund` runs, then it is paid at once with a refund number; given an item over Rs 1,000, then **no money moves** and the answer carries a refund ticket (`refund_review`, high) with number, status and amount; given an ineligible item, then it is refused and nothing is created.
- T9-a: Given a message that creates a ticket, when the chat answer comes back, then the reply ends with the ticket number, its status and the sentence "Our team replies within 24 hours."
- T10-a: Given two customers with tickets (one with an internal note), when each asks for their tickets, then each sees only their own tickets with only number, status, summary, order and staff reply — never the internal note, never the other customer's.
- T11-a: Given a refund ticket, when staff list tickets, open one, reply, change its status, approve and reject, then: the list is open tickets only, urgent first then oldest; a reply saves the text and sets `waiting_on_customer`; status changes obey T3; approving runs every refund rule again and either pays (ticket resolved) or shows the error with nothing paid; rejecting saves the reason as the staff reply and resolves the ticket.
- T12-a: Given a hand-over, a ticket change, a paid refund and a refund ticket, when the log file is read, then `escalated` (reason, ticket_id), `ticket_created` (ticket_id, reason, priority), `ticket_updated` (ticket_id, status), `refund_paid` (refund_id, amount) and `refund_ticket` (ticket_id, amount) are there, in the Phase 1 line format.
- T13-a: Given the running backend, when its routes are listed, then there is no route that lets a customer approve a refund or change a ticket status.
- X3-a: Given a paid refund, when a fresh store and desk are opened on the same database file (a "restart"), then the refund is still listed.
- X4-a: see T6-b (triage failure never loses a ticket).

## 5. Edge cases
- The same customer hands over the same issue twice in a row (T7): one ticket number, a note added, no duplicate queue entries.
- Approving a refund whose item was already refunded or is otherwise no longer eligible (R13/R9): nothing is paid, the error is shown, the ticket stays as it was.
- Replying to or approving a `closed`/`resolved` ticket: refused with an error, never a crash (T3).
- Triage fails or is slow: the ticket is still created (X4), with the reason's defaults.
- A refund ticket with missing fields (hand-edited row): approve refuses with an error instead of paying blindly.

## 6. Not included
- Counting 3 blocked messages into a `chat_flagged` ticket (G4): the counting lives with the guardrail middleware — **Feature 8**; the desk already accepts the `chat_flagged` reason.
- Rate limiting, login lockout, help-page prompt-injection guard, extra middleware order and the eval scores — Feature 8 (G13–G18, E1–E3).
- The web page (login, chat, My tickets, buttons) — Feature 7 (W1–W8).
- Phase 1 staff copilot chat — unchanged, keeps all its rules.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| T2 lists only SKU and amount on a refund ticket, but T11 approval must re-check every rule again — including the refund reason. Store the requested reason on the ticket too? | Yes — recorded as an extra field next to SKU/amount; T2's list is not changed, only extended where T11 needs it. |
| When does the `chat_flagged` ticket get created (T4 table)? | Feature 8, with the guardrail middleware that counts the blocked messages; Feature 6 only makes sure the reason exists and works. |
| Where do the staff commands live? | The terminal, exactly as TECH-REQUIREMENTS section 3 writes them: `python -m copilot.cli staff tickets / ticket T-0001 / reply / status / approve / reject`. |

## 8. Change log
- v1.1 (2026-12-27): T4-b added after the by-hand try-it showed one court message opening two tickets (the backend's `legal` hand-over plus the model's own `create_ticket` call with `asked_for_human`). One message must give one ticket number.
- v1 (2026-12-27): first version, written from CLIENT-BRIEF-PHASE-2.md T1 to T13, X3, X4 and TECH-REQUIREMENTS-PHASE-2.md sections 3, 5 and 6.
