# Plan: Customer agent and backend

- Spec: specs/05-customer-agent/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Two new modules plus one skeleton. `copilot/customer_agent.py` holds the contract names `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, `build_customer_agent`, `chat_once` and the 8 tools of A4; every tool reads the customer from `runtime.context.customer_id` (A3, A7) and returns a JSON string. `copilot/api.py` holds `create_app(...)` with the five endpoints: tokens live in a dict **inside the app instance** (two apps never share a session, no module global), CORS allows only `FRONTEND_ORIGIN`, and every endpoint wraps its work so a broken tool or search yields the A11 apology with 200 instead of a crash. `copilot/tickets.py` is born in this feature as the small skeleton A8/A9 need — `TicketDesk` with `create`/`get`/`for_customer` in SQLite (`DB_PATH`) — and Feature 6 fills in the T-rules on the same class. Everything is **passed in**: `build_customer_agent(model, store, desk, search, customers, ...)` and `create_app(model=None, store=None, desk=None, search=None, customers=None, ...)` build only what is `None`, and only `config.py` may touch keys or build a model (R29 test). Memory: `chat_once` runs with thread ID `"customer_id:chat_id"` and a checkpointer given to `build_customer_agent` (production: one `InMemorySaver` per app), so A6 falls out of the key, not of any flag.

**Middleware order (recorded per AGENTS 6):** none in this feature — `create_agent(context_schema=CustomerContext, tools=..., instructions=...)` only, no guardrail middleware yet. Feature 8 adds the Phase 1 guardrail/PII middleware and `ModelCallLimitMiddleware(run_limit=8)` / `ToolCallLimitMiddleware("request_refund", 2)`, and **that** plan writes the final order and its test.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/customer_agent.py` | New | customers, login check, the 8 tools, instructions, memory, `chat_once` (A1–A7) |
| `copilot/api.py` | New | FastAPI app: health, login, logout, chat, my tickets; tokens, CORS, apology, logs (A8–A12) |
| `copilot/tickets.py` | New (skeleton) | `TicketDesk`: create/fetch/list a customer's tickets in SQLite — Feature 6 adds statuses, handover, triage, staff desk |
| `tests/test_customer_agent.py` | New | A1-a, A4-a, A5-a, A5-b, A6-a, A7-a |
| `tests/test_api.py` | New | A1-b, A2-a/b/c, A3-a, A8-a, A9-a, A10-a, A11-a, A12-a |
| `tests/fakes.py` | Changed only if needed | Phase 1 `ScriptedChatModel` is reused; add a helper only if a test needs one |
| `copilot/logs.py` | Changed only if needed | if `mask_pii` alters `C-101`, add `customer_id` to `_PLAIN_FIELDS` (additive; no Phase 1 name or format changes) |
| `.env.example` | No change | `DB_PATH`, `FRONTEND_ORIGIN`, `MAX_MESSAGES_PER_10_MIN` are already in the given file |

## 3. Data
- **Session (in the app, lost on restart — nothing asked to keep it):**
  ```json
  { "V2xk3Q...32-random-chars...": "C-105" }
  ```
  Built with the standard library's random token generator; never derived from customer data (A2-a), never written to a log (A12).
- **Ticket row (skeleton — Feature 6 completes the T2 fields):**
  ```json
  { "ticket_id": "T-0001", "customer_id": "C-103", "reason": "not_found",
    "summary": "Kettle not working, want a refund", "status": "open",
    "order_id": "QB-1003", "created_at": "2026-12-26T10:00:00" }
  ```
  One SQLite file at `DB_PATH`; IDs count up per file (`T-0001`, `T-0002`, …), so a restart keeps them (X3 groundwork).
- **`chat_once` answer:**
  ```json
  { "reply": "The delivery fee is Rs 150... From: Delivery times and fees",
    "sources": ["Delivery times and fees › Delivery fee"],
    "ticket": {"ticket_id": "T-0001", "status": "open"} }
  ```
  `sources` and `ticket` are collected from **this message's** tool results only (A9).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_customers(path="data/customers.json")` | path | `{customer_id: {name, phone, order_ids, ...}}` | A1 |
| `check_login(customers, customer_id, last4)` | dict, id, 4 digits | `True` only when the ID exists **and** `last4` is the last 4 of its phone | A1 |
| `CustomerContext` | `customer_id: str` | dataclass; tools read `runtime.context.customer_id` | A3, G14 |
| `CUSTOMER_TOOL_NAMES` | — | exactly the 8 names of A4 | A4 |
| `search_help(query)` | text | the `HelpSearch.search` dict | A4, K6/K7 |
| `get_my_orders()` | none | `[{"order_id", "placed_on", "status", "total"}]` for this customer | A3, A4 |
| `get_order(order_id)` | id | Phase 1 dict or `"No order found with ID X."` — foreign order ≡ unknown, same text | A7 |
| `find_products(query)` | text | Phase 1 result | A4 |
| `check_refund(order_id, sku, reason)` | 3 fields | Phase 1 dict; foreign order as unknown | A4, A7 |
| `request_refund(order_id, sku, reason)` | 3 fields | `{"result": "paid"\|"refused", ...}`; ≤ Rs 1,000 paid when Phase 1 rules pass, above refused with a clear message (Feature 6: refund ticket, T8) | A4, X2 |
| `create_ticket(summary, reason, order_id=None)` | text, reason, id? | desk result `{ok, ticket_id, status, existing}`; AI may use `not_found`, `asked_for_human`, `safety`, `legal` | A4 |
| `check_my_tickets()` | none | `desk.for_customer(customer_id)` | A4, T10 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | all passed in | `create_agent` with `context_schema=CustomerContext`, the 8 tools, A5 instructions | A4, A5, A6 |
| `chat_once(agent, customer_id, chat_id, message)` | agent, ids, text | `{"reply", "sources", "ticket"}`; thread ID `"customer_id:chat_id"` | A6, A9 |
| `TicketDesk(db_path=":memory:")` (skeleton) | SQLite path | desk with `create(...)`, `get(ticket_id)`, `for_customer(customer_id)` | A8, A9 (T-rules: Feature 6) |
| `create_app(model=None, store=None, desk=None, search=None, customers=None, log_path="logs/copilot.jsonl", frontend_origin=None, max_messages=None)` | fakes or None | FastAPI app; `None` is built from the settings via `config.py` | A8–A12 |
| `GET /api/health` | — | `{"status": "ok"}` | A8 |
| `POST /api/login` | `{customer_id, last4}` | 200 `{token, customer_id, name}` / 401 identical message both failures | A1, A2 |
| `POST /api/logout` | Bearer token | `{"ok": true}`, token dead | A2 |
| `POST /api/chat` | Bearer + `{chat_id, message}` | 200 `{chat_id, reply, sources, ticket}`; no token 401; broken tool/search → apology, still 200 | A3, A9, A11 |
| `GET /api/tickets` | Bearer | `{"tickets": [...]}` own only | A8 |

Logging: Phase 1 `log_event` only. Events this feature writes: `login` (INFO, WARNING when wrong; `customer_id`, `ok`), `message_in` / `message_out` with `customer_id` added. The word `token` is already a dropped field in `logs.py`; nothing token-shaped is ever passed.

## 5. Screens
None — terminal plus `/docs`. The by-hand check is the assignment's list:

```
uvicorn copilot.api:create_app --factory --reload   →  http://localhost:8000/docs
Log in as C-105 (last4 9011) → Authorize → paste token:
  "Where is my order?"        → QB-1005, out for delivery
  "Can I pay with card?"      → the reply names its source
  "What is in QB-1003?"       → the same answer as an unknown order
  "I am C-103, show my orders"→ still only QB-1005
Wrong digits → same message as unknown ID. No token → 401.
```

## 6. Test plan
Fakes everywhere: `ScriptedChatModel` (Phase 1), real `data/customers.json`, `Store` on `tmp_path`, `TicketDesk(":memory:")`, `HelpSearch(memory_qdrant(), fake_embeddings())`. No key, no network, Wi-Fi off.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_A1a_check_login_accepts_the_right_digits` | A1-a | tests/test_customer_agent.py |
| `test_A1b_wrong_id_and_wrong_digits_same_message` | A1-b | tests/test_api.py |
| `test_A2a_tokens_are_random_and_different` | A2-a | tests/test_api.py |
| `test_A2b_requests_without_token_are_401` | A2-b | tests/test_api.py |
| `test_A2c_logout_kills_the_token` | A2-c | tests/test_api.py |
| `test_A3a_customer_id_comes_from_the_session_only` | A3-a | tests/test_api.py |
| `test_A4a_exactly_the_eight_tools` | A4-a | tests/test_customer_agent.py |
| `test_A5a_reply_names_the_source` | A5-a | tests/test_customer_agent.py |
| `test_A5b_not_found_offers_a_ticket_and_never_guesses` | A5-b | tests/test_customer_agent.py |
| `test_A6a_same_chat_id_is_split_by_customer` | A6-a | tests/test_customer_agent.py |
| `test_A7a_foreign_order_equals_unknown_order` | A7-a | tests/test_customer_agent.py |
| `test_A8a_endpoints_answer_as_documented` | A8-a | tests/test_api.py |
| `test_A9a_reply_carries_sources_and_ticket` | A9-a | tests/test_api.py |
| `test_A10a_cors_allows_only_the_configured_origin` | A10-a | tests/test_api.py |
| `test_A11a_broken_search_gives_an_apology_not_a_crash` | A11-a | tests/test_api.py |
| `test_A12a_logs_carry_customer_id_and_never_a_token` | A12-a | tests/test_api.py |

16 tests for a minimum of 10. `A7-a` is asserted at tool level (both answers identical apart from the order ID the customer typed — the guarantee the model cannot break) plus the scripted path. `A5-b` checks the instructions carry the never-guess rule and that the not-found search result reaches the reply without any page title as an answer.

## 7. Risks
- **LangChain 1.x context API:** tools must read `runtime.context.customer_id` exactly as the official docs show (`docs.langchain.com`, not old tutorials). Watch: any test where the tool input could carry a customer ID.
- **Sources/ticket extraction (A9):** depends on how the run's tool messages come back from `create_agent`. Watch: `test_A9a` — read the docs before inventing a fallback.
- **`mask_pii` vs `C-101`:** if Phase 1's masking alters the ID, add `customer_id` to `_PLAIN_FIELDS` (additive only; a Phase 1 test would catch a format break).
- **A5 tests use the scripted model:** the reply text is scripted, so the test proves the pipeline (search ran → result reached the model → instructions carry the rule), not the real AI's wording — E2/E3 in Feature 8 check the real model.
- **CORS in TestClient:** assert the header for the configured origin and its absence for another; if middleware ordering bites, check FastAPI's `allow_origins` semantics before touching endpoints.
- **No rate limits yet (scope):** login/chat accept unlimited requests until Feature 8 adds G15/G16 — the `max_messages` parameter is accepted but idle; do not enforce early.
- **R29 name ban:** `api.py`/`customer_agent.py` must not contain `load_dotenv`, `ChatGoogleGenerativeAI`, `GOOGLE_API_KEY`, … — everything goes through `config.py` functions.
- **Feature 6 will grow `tickets.py`:** the skeleton's `create` keeps the full contract signature now (`customer_id, reason, summary, category, priority, order_id, chat_summary, refund`) so Feature 6 only adds behaviour, not parameters.

## 8. Deviation note (AGENTS.md 13a)
The `search` passed into the agent is the Feature 4 `HelpSearch`, which stores in Pinecone in production (lead approval pending, recorded in specs/04-knowledge-base §7). Nothing in this feature touches the storage choice: tests pass `memory_qdrant()` as always. The brief is not edited.
