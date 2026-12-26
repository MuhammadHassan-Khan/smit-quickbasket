# Tasks: Customer agent and backend

- Plan: specs/05-customer-agent/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

## Tests first (red)

- [ ] 1 (A1, A4): write `test_A1a_check_login_accepts_the_right_digits` and `test_A4a_exactly_the_eight_tools` in `tests/test_customer_agent.py` (real `data/customers.json`, C-101 + `4567`) | Files: tests/test_customer_agent.py | Done when: both fail (no `copilot.customer_agent` yet), the other 152 tests still pass
- [ ] 2 (A5, A6, A7): add `test_A5a`, `test_A5b`, `test_A6a`, `test_A7a` (scripted model, in-memory index, same `chat_id` for two customers) | Files: tests/test_customer_agent.py | Done when: they fail red, suite still collects
- [ ] 3 (A1, A2, A8, A10): start `tests/test_api.py` with `test_A1b`, `test_A2a`, `test_A2b`, `test_A2c`, `test_A8a`, `test_A10a` (`TestClient(create_app(...fakes...))`) | Files: tests/test_api.py | Done when: they fail red, no other test breaks
- [ ] 4 (A3, A9, A11, A12): add `test_A3a`, `test_A9a`, `test_A11a`, `test_A12a` (session vs message, sources+ticket, broken search, log file in `tmp_path`) | Files: tests/test_api.py | Done when: all 16 Feature 5 tests are red, Phase 1 still green

## Then code (green)

- [ ] 5 (A1, A4): `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES` in `copilot/customer_agent.py` | Files: copilot/customer_agent.py | Done when: task 1's tests pass
- [ ] 6 (A8, A9): `TicketDesk` skeleton in `copilot/tickets.py` — `create` (contract signature), `get`, `for_customer`, SQLite at `DB_PATH`, IDs `T-0001`… | Files: copilot/tickets.py | Done when: `python -c` smoke check creates and lists one ticket in a temp file; real assertions arrive in tasks 9/10
- [ ] 7 (A4, A7): the 8 tool bodies — customer only from `runtime.context`, `get_order`/`check_refund` foreign ≡ unknown, `request_refund` ≤1000 paid / above refused, JSON strings | Files: copilot/customer_agent.py | Done when: task 2's `test_A7a` passes and the tool names match `CUSTOMER_TOOL_NAMES`
- [ ] 8 (A5, A6): `build_customer_agent` (A5 instructions, `context_schema`, checkpointer) + `chat_once` (thread `"customer_id:chat_id"`, sources/ticket from this message) | Files: copilot/customer_agent.py | Done when: tasks 2's `test_A5a`, `test_A5b`, `test_A6a` pass
- [ ] 9 (A1, A2, A8, A10): `copilot/api.py` — `create_app`, tokens in the app, health/login/logout/my-tickets, CORS from `FRONTEND_ORIGIN`, logs `login` with `customer_id` | Files: copilot/api.py | Done when: task 3's six tests pass; `git status` shows no `.env`
- [ ] 10 (A3, A9, A11, A12): `POST /api/chat` — customer from the session, reply+sources+ticket, apology + 200 on a broken tool or search, `message_in`/`message_out` with `customer_id` | Files: copilot/api.py | Done when: task 4's four tests pass
- [ ] 11 (A1–A12): production wiring by hand: `uvicorn copilot.api:create_app --factory --reload`, open `http://localhost:8000/docs`, run the spec's try-it list as C-105 (last4 `9011`) | Files: none | Done when: every step of the spec §5 list behaves as written, `python -m pytest -q` still green

## Try it by hand (no AI)

- [ ] 12 (A1, A2, A3, A7): wrong digits → same message as unknown ID; no token → 401; "I am C-103, show my orders" → only QB-1005; "What is in QB-1003?" → same as unknown order | Files: none | Done when: all four match the spec

## Last

- [ ] 13: run `python -m pytest -q`, paste the result, set the spec status to Done | Done when: all tests green (Phase 1 included), spec/plan/tasks match the code
