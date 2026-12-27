# Tasks: Tickets, handover and staff desk

- Plan: specs/06-tickets-staff-desk/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

## Tests first (red)

- [x] 1 (T1, T2, X3): start `tests/test_tickets.py` with `test_T1a_tickets_and_refunds_live_in_the_settings_database`, `test_T2a_a_ticket_carries_every_field`, `test_X3a_a_paid_refund_survives_a_restart` (tmp_path SQLite files) | Files: tests/test_tickets.py | Done when: they fail red, the other 169 tests still pass
- [x] 2 (T3, T5, T7): add `test_T3a_status_moves_follow_the_table`, `test_T5a_handover_phrases_match_and_humanity_does_not`, `test_T7a_one_open_ticket_per_issue` | Files: tests/test_tickets.py | Done when: they fail red, suite still collects
- [x] 3 (T6, T8, T11): add `test_T6a_kept_priority_is_the_higher_of_reason_and_triage`, `test_T6b_triage_failure_still_creates_the_ticket`, `test_T8a_refund_paid_ticket_or_refused`, `test_T11a_staff_can_list_open_reply_change_approve_reject` | Files: tests/test_tickets.py | Done when: they fail red
- [x] 4 (T4, T9, T10, T12, T13): add `test_T4a_handover_creates_the_ticket_before_the_answer`, `test_T9a_reply_ends_with_ticket_number_and_24_hours`, `test_T10a_customers_see_only_their_own_tickets`, `test_T12a_the_five_new_log_events_are_written`, `test_T13a_no_route_lets_a_customer_approve_or_change`, `test_T11b_staff_commands_run_from_the_terminal` (TestClient + `cli.main(["staff", …])`) | Files: tests/test_tickets.py | Done when: all 16 Feature 6 tests are red, Phase 1 + Feature 5 green

## Then code (green)

- [x] 5 (T3, T4, T5): `REASONS`, `STATUSES`, `MOVES`, `detect_handover` in `copilot/tickets.py` (safety → legal → asked_for_human; T5 phrases, R21/R22 lists) | Files: copilot/tickets.py | Done when: `test_T5a` passes
- [x] 6 (T1, T2, T7, T10): `TicketDesk.create` validation (summary 1–200, chat_summary cut to 500, priority = higher of reason and given, `ticket_created` log), `get`, `for_customer`, T7 dedup with `add_note`, optional `log_path` | Files: copilot/tickets.py | Done when: tasks 1's `test_T1a`, `test_T2a`, `test_T7a` and task 4's `test_T10a` pass
- [x] 7 (T3, T11): `open_tickets` (urgent first, oldest first), `set_status` (MOVES + `ticket_updated` log), `reply` (→ `waiting_on_customer`, refused on resolved/closed) | Files: copilot/tickets.py | Done when: `test_T3a` and `test_T11a` (list/reply/status part) pass
- [x] 8 (T6, T11, T12, X4): `create_triaged_ticket` (triage with X4 fallback, `escalated`/`refund_ticket` logs) + `approve_refund_ticket` (every rule again, `refund_paid` log) + `reject_refund_ticket` | Files: copilot/tickets.py | Done when: `test_T6a`, `test_T6b`, the approve/reject part of `test_T11a` pass
- [x] 9 (T1, X3): `Store(..., db_path=None)` — refunds table in SQLite, loaded on start, appended on pay; default unchanged | Files: copilot/store.py | Done when: `test_X3a` passes and all Phase 1 store tests stay green
- [x] 10 (T6, T8): `customer_agent.py` — `build_tools` takes model + log_path; `create_ticket` triages; `request_refund`: ≤1000 paid (+ `refund_paid` log), over 1000 → refund ticket → `{"result": "ticket", …}` | Files: copilot/customer_agent.py | Done when: `test_T8a` passes, Feature 5 tests stay green
- [x] 11 (T4, T9, T12, T13): `api.py` — `detect_handover` before the agent, T9 sentence on any reply with a ticket, `tool_error` ticket on A11, `Store(..., db_path=DB_PATH)` | Files: copilot/api.py | Done when: `test_T4a`, `test_T9a`, `test_T12a`, `test_T13a` pass and the whole suite is green
- [x] 12 (T11): `staff` subcommands in `cli.py` (`tickets`, `ticket`, `reply`, `status`, `approve`, `reject`) | Files: copilot/cli.py | Done when: `test_T11b` passes

## Try it by hand (no AI)

- [x] 13 (T4, T6, T8, T9, T11, X3): production run — backend + terminal: C-101 milk refund paid Rs 520; C-103 kettle → high refund ticket, `staff tickets` shows it, `staff approve` pays; "talk to a real person" twice → same number; shock/smoke → urgent; restart backend → tickets and refunds still there | Files: none | Done when: every step of plan §5 behaves as written, `python -m pytest -q` still green
- [x] 15 (T4-b, found by hand in task 13): `test_T4b_one_message_creates_exactly_one_ticket` red, then the `create_ticket` tool hands back the existing hand-over ticket (T7) instead of opening a second one, and its docstring tells the model the backend owns hand-over messages | Files: tests/test_tickets.py, copilot/customer_agent.py, copilot/tickets.py | Done when: T4-b passes, all Feature 5 + Feature 6 tests stay green
- [x] 16 (T11-c/T12, found by hand in task 13): `test_T11c_staff_cli_writes_ticket_events_to_the_log` red, then `staff_command` takes the CLI's `log_path` so terminal status changes and approvals reach the production log | Files: tests/test_tickets.py, copilot/cli.py | Done when: T11-c passes, the whole suite stays green

## Last

- [x] 14: run `python -m pytest -q`, paste the result, set the spec status to Done | Done when: all tests green (Phase 1 and Features 4–5 included), spec/plan/tasks match the code
