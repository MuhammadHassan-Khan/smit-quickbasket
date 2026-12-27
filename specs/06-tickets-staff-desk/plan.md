# Plan: Tickets, handover and staff desk

- Spec: specs/06-tickets-staff-desk/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
`copilot/tickets.py` grows from the Feature 5 skeleton into the full contract: the constants (`REASONS`, `STATUSES`, `MOVES`), `detect_handover`, the desk's T2 validation + T7 dedup, the staff moves (`open_tickets`, `set_status`, `reply`, `add_note`), the refund moves (`approve_refund_ticket`, `reject_refund_ticket`) and one helper, `create_triaged_ticket`, which every creation path shares: triage the text (X4: any failure keeps the reason's defaults), then `desk.create` with the higher of T4 and triage priority (T6), then the `escalated`/`refund_ticket` log lines (T12). `request_refund` (T8) in `customer_agent.py` changes its over-Rs-1,000 branch from "refuse" to "refund ticket", and pays + logs `refund_paid` at Rs 1,000 or less. `api.py` runs `detect_handover` **before** the agent (T4), appends the T9 sentence ("Ticket T-0001 (open). Our team replies within 24 hours.") to every reply that carries a ticket, and turns an A11 crash into a `tool_error` ticket plus the existing apology. `Store` gets one optional `db_path`: set, it keeps paid refunds in the same SQLite file as the tickets (T1, X3); unset (every Phase 1 call), behaviour is byte-identical to today. The `staff` subcommands land in `cli.py` exactly as TECH-REQUIREMENTS §3 writes them. Everything is passed in (R29): `create_triaged_ticket(desk, model, …)` takes the model from `build_customer_agent`'s argument, tests pass the fake with scripted `structured_replies`.

**Middleware order (recorded per AGENTS 6):** still none in this feature — Feature 8 adds the guardrails and writes the final order plus its test. `chat_flagged` (G4 counting) is Feature 8 too (spec §6); the desk accepts the reason from now on.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | Changed (main) | constants, `detect_handover`, full `TicketDesk`, `create_triaged_ticket`, approve/reject (T1–T7, T10–T12, X4) |
| `copilot/customer_agent.py` | Changed | `build_tools` takes the model + log path; `create_ticket` triages (T6); `request_refund` T8 branches; `refund_paid` logged |
| `copilot/api.py` | Changed | hand-over before the agent (T4), T9 sentence, `tool_error` ticket on A11, store on the DB file (X3) |
| `copilot/store.py` | Changed (additive) | optional `db_path`: paid refunds load/save in SQLite (X3); default `None` = today's in-memory list |
| `copilot/cli.py` | Changed (additive) | `staff tickets / ticket / reply / status / approve / reject` (T11) |
| `tests/test_tickets.py` | New | 16 tests: T1-a … T13-a, X3-a, plus the staff CLI |
| `copilot/config.py` | No change | `get_setting` (Feature 5) already reads `DB_PATH` |
| `tests/test_api.py`, `tests/test_customer_agent.py` | No change expected | Feature 5 tests must stay green as they are |

## 3. Data
- **Ticket row** (same table Feature 5 created — one additive column):
  ```json
  { "ticket_id": "T-0001", "customer_id": "C-103", "reason": "refund_review",
    "summary": "Refund over Rs 1,000 needs review: Kettle E-205 of QB-1003",
    "category": "refund", "priority": "high", "status": "open",
    "order_id": "QB-1003", "chat_summary": "…masked…",
    "staff_reply": null, "internal_note": null,
    "refund_sku": "E-205", "refund_amount": 1850, "refund_reason": "not_working",
    "created_at": "…", "updated_at": "…" }
  ```
  `refund_reason` is the spec §7 answer-1 extension: without it T11 cannot re-run R9–R13 on approval.
- **Refund row** (new table in the same file, X3):
  ```json
  { "refund_id": "RF-0001", "order_id": "QB-1001", "sku": "D-101",
    "refund_reason": "damaged", "amount": 520 }
  ```
  `Store(db_path=...)` loads them at start and appends on every paid refund; `list_refunds()` reads the same list as today.
- **T9 sentence** (appended to the reply, exact): `Ticket {ticket_id} ({status}). Our team replies within 24 hours.`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `REASONS` | — | the 7 reasons → default priority | T4 |
| `STATUSES`, `MOVES` | — | the T3 table as data | T3 |
| `detect_handover(text)` | message | `"safety"` \| `"legal"` \| `"asked_for_human"` \| `None`, checked in that order; T5 phrases and R21/R22 word lists, capitals/extra spaces fine | T4, T5 |
| `create_triaged_ticket(desk, model, text, customer_id, reason, summary=None, order_id=None, chat_summary="", refund=None)` | all passed in | the `desk.create` result; triage failure → reason's defaults (X4); logs `escalated` for hand-over reasons and `refund_ticket` when `refund` is set | T6, T12, X4 |
| `TicketDesk(db_path=":memory:", log_path=None)` | SQLite path, optional log | the desk; `log_path=None` = no logging (tests) | T1 |
| `desk.create(customer_id, reason, summary, category="other", priority=None, order_id=None, chat_summary="", refund=None)` | exact contract | `{"ok": True, ticket_id, status, existing}` or `{"ok": False, "error"}`; summary 1–200, chat_summary cut to 500, priority = higher of `REASONS[reason]` and given; T7: same customer + same order (or same reason without an order) still open → note + same number, `existing: True`; logs `ticket_created` | T2, T6, T7, T12 |
| `desk.get(ticket_id)` | id | every T2 field as a dict, or `None` | T2 |
| `desk.open_issue(customer_id, reason, order_id=None)` | customer, reason, order | the customer's still-open ticket for that order (or that reason when there is none), else `None`; what `create` and the T4-b guard share | T7, T4-b |
| `desk.for_customer(customer_id)` | id | only `ticket_id, status, summary, order_id, staff_reply` | T10 |
| `desk.open_tickets()` | — | not resolved/closed, urgent first then oldest | T11 |
| `desk.set_status(ticket_id, status)` | id, status | `{"ok": True}` or `{"ok": False, "error"}` per `MOVES`; logs `ticket_updated` | T3, T12 |
| `desk.reply(ticket_id, text)` | id, text | saves staff reply, status → `waiting_on_customer`; refused on `resolved`/`closed` | T11 |
| `desk.add_note(ticket_id, text)` | id, text | appends to the internal note | T7 |
| `approve_refund_ticket(desk, store, ticket_id)` | desk, store, id | `store.issue_refund` (every rule again): ok → ticket resolved + `refund_paid` log + `{"ok": True, refund_id, amount}`; not ok → `{"ok": False, error}`, nothing paid, ticket unchanged | T11, R14 |
| `reject_refund_ticket(desk, ticket_id, reason)` | id, reason | staff reply = reason, status → `resolved` (or error on `closed`) | T11 |
| `build_tools(store, desk, search, customers, model=None, log_path=None)` | internal | the 8 tools; `create_ticket` and `request_refund` call `create_triaged_ticket`; `create_ticket` first hands back the existing hand-over ticket when this message already handed over (T4-b); `request_refund`: ≤1000 paid + `refund_paid` log, >1000 → refund ticket → `{"result": "ticket", "ticket_id", "status", "amount"}`, ineligible → refused | T6, T8, T4-b |
| `Store(data_dir, today, db_path=None)` | additive kwarg | paid refunds in SQLite when `db_path` given; `None` = exactly Phase 1 behaviour | T1, X3 |
| `create_app(...)` | unchanged signature | + `detect_handover` before the agent, T9 sentence on any reply with a ticket, `tool_error` ticket on A11, `Store(..., db_path=DB_PATH)` | T4, T9, T12 |
| `python -m copilot.cli staff …` | `tickets` \| `ticket ID` \| `reply ID "text"` \| `status ID S` \| `approve ID` \| `reject ID "reason"` | printed result, exit codes like the other commands; its desk logs the T12 events to the CLI's `log_path` | T11, T12 |

## 5. Screens
The staff desk is the terminal (no web page until the bonus). The by-hand check is the assignment's list:

```
As C-101 "The milk was spoiled, refund please"      -> paid at once (Rs 520)
As C-103 "My kettle is not working"                 -> no money, a high refund ticket
     python -m copilot.cli staff tickets            -> the ticket is there, high priority
     python -m copilot.cli staff approve T-000x     -> paid (every rule re-checked)
As C-103 "I want to talk to a real person", twice   -> the same ticket number
"The kettle gave a shock and smoke came out"        -> an urgent ticket
Restart the backend                                 -> tickets and refunds are still there
```

## 6. Test plan
Fakes everywhere: scripted model (with `structured_replies` for triage), `TicketDesk(":memory:")` or `tmp_path` files, `Store(db_path=tmp_path/…)`, `TestClient(create_app(...))`. No key, no network.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_T1a_tickets_and_refunds_live_in_the_settings_database` | T1-a | tests/test_tickets.py |
| `test_T2a_a_ticket_carries_every_field` | T2-a | tests/test_tickets.py |
| `test_T3a_status_moves_follow_the_table` | T3-a | tests/test_tickets.py |
| `test_T4a_handover_creates_the_ticket_before_the_answer` | T4-a | tests/test_tickets.py |
| `test_T5a_handover_phrases_match_and_humanity_does_not` | T5-a | tests/test_tickets.py |
| `test_T6a_kept_priority_is_the_higher_of_reason_and_triage` | T6-a | tests/test_tickets.py |
| `test_T6b_triage_failure_still_creates_the_ticket` | T6-b (X4) | tests/test_tickets.py |
| `test_T7a_one_open_ticket_per_issue` | T7-a | tests/test_tickets.py |
| `test_T8a_refund_paid_ticket_or_refused` | T8-a | tests/test_tickets.py |
| `test_T9a_reply_ends_with_ticket_number_and_24_hours` | T9-a | tests/test_tickets.py |
| `test_T10a_customers_see_only_their_own_tickets` | T10-a | tests/test_tickets.py |
| `test_T11a_staff_can_list_open_reply_change_approve_reject` | T11-a | tests/test_tickets.py |
| `test_T11b_staff_commands_run_from_the_terminal` | T11-a (CLI) | tests/test_tickets.py |
| `test_T12a_the_five_new_log_events_are_written` | T12-a | tests/test_tickets.py |
| `test_T13a_no_route_lets_a_customer_approve_or_change` | T13-a | tests/test_tickets.py |
| `test_X3a_a_paid_refund_survives_a_restart` | X3-a | tests/test_tickets.py |

16 tests for a minimum of 12. `T4-a` and `T9-a` run through `TestClient` so "before the agent answers" is proven end to end; `T11-b` drives `cli.main(["staff", …])` with a scripted `write`, so the printed desk is checked without a terminal.

## 7. Risks
- **Triage adds one model call per ticket.** Watch: the fake's `structured_replies` must be scripted where the test wants triage's category/priority; an empty script raises, which is exactly X4's path — a test could pass for the wrong reason. Keep `T6-a` (scripted) and `T6-b` (broken) apart.
- **Two SQLite connections (store + desk) on one file.** Writes are committed immediately and the app is sequential; if a "database is locked" ever appears, switch the connections to `timeout=` or one connection — do not add a cache.
- **T7 matching:** order IDs are normalised on both sides; the "no order" branch matches on reason + `order_id IS NULL`, only statuses that are not `resolved`/`closed`.
- **`reply` on a ticket whose status does not allow `waiting_on_customer`:** refused with an error (T3 is the source of truth); `resolved`/`closed` never accept a reply.
- **Double ticket mention (T9):** the agent may already name the ticket in its reply; the T9 sentence is appended anyway — the rule says the reply *gives* the number, and one exact sentence is easier to test than a conditional.
- **A11 becomes a `tool_error` ticket:** the Feature 5 test only asserts apology + 200 + sources `[]`, so it must stay green — run the whole suite right after task 11.
- **`Store` default path unchanged:** every Phase 1 test constructs `Store(...)` without `db_path`; `git grep "db_path"` must show only the new call sites.

## 8. Deviation note (AGENTS.md 13a)
No new vector-store contact: this feature never embeds or searches. The three recorded extensions beyond the contract's literal wording are in the spec §7 answers (refund reason on the ticket, `chat_flagged` in Feature 8, staff commands as terminal subcommands) plus two additive optional parameters (`TicketDesk.log_path`, `Store.db_path`) that default to today's behaviour. The given briefs are not edited.
