# Spec: Customer agent and backend

- Feature: 05 Customer agent
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
The website customer chats with an assistant that answers help questions from the help center (Feature 4), looks up only their own orders, and hands problems to our team. Everything runs behind a small backend: customers log in with their ID and the last 4 phone digits, every request carries a session token, and the customer's identity always comes from that session — never from what is typed or what the AI says. This is the customer-facing half of the assistant; the staff terminal copilot keeps working unchanged.

## 2. User stories
- As a customer, I log in once with my ID and last 4 digits and then chat without proving who I am again.
- As a customer, I get answers from the official help pages with the source named, so I can trust and check them.
- As a customer, I see only my own orders and tickets — even if I type someone else's order number.
- As a customer whose problem the assistant cannot solve, I get an apology and a ticket offer instead of a made-up answer.
- As the client, I want every customer line in the log to say which customer it was, with no session token ever written down.

## 3. Rules
### Login
- A1: A customer logs in with their customer ID (like `C-101`) and the last 4 digits of their phone number. A wrong ID and wrong digits get the **same** answer, so nobody can learn which IDs exist by trying.
- A2: A successful login returns a session token that cannot be guessed. Every later request must carry it; without it (or with a made-up one) the request is refused with 401. Logging out kills the token.
- A3: The customer's ID is read from the session only — never from the message text and never from what the AI says.

### The assistant
- A4: The assistant has **exactly these 8 tools**: `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, `check_my_tickets`. No ninth tool, none missing.
- A5: Its instructions say: answer help questions only from `search_help` results and name the source ("From: Refund policy"); when the search says "not found", say so and offer a ticket, never guess; take every order fact from tools; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; never talk about other customers.
- A6: The assistant remembers earlier messages of the same chat. Different chats share nothing. One customer can never continue another customer's chat, even with the same chat ID — the memory is keyed by customer *and* chat.
- A7: Asking about an order that belongs to somebody else gives **exactly the same answer** as asking about an order that does not exist.

### Backend
- A8: The backend offers: log in, log out, send a chat message, list my tickets, and a health check.
- A9: A chat answer contains the reply text, the sources used in that message, and the ticket (number and status) if one was created in that message.
- A10: A request without a valid token is refused (401). Only the website address in the settings may call the backend from a browser (CORS).
- A11: If a tool or the help center breaks, the customer gets an apology and an offer of a ticket. The backend never crashes — no 500, no dead process.
- A12: Logs follow the Phase 1 format, and every customer line also carries the customer ID. Session tokens are never logged, not even inside other fields.

### Scope note (agreed split with Feature 6)
- The full ticket rules (statuses, handover detection, triage, one open ticket per issue, refund tickets, staff desk) are **Feature 6** (T1–T13). Feature 5 only builds the small ticket store the wiring needs: create a ticket, fetch a ticket, list a customer's tickets — enough for A8, A9 and the `create_ticket`/`check_my_tickets` tools.
- `request_refund` in Feature 5 runs the Phase 1 refund rules on the customer's own order and pays refunds of Rs 1,000 or less; above Rs 1,000 it refuses with a clear message. Feature 6 turns that refusal into a refund ticket (T8).
- Rate limits and lockout (429, G15/G16) and the extra guardrail middleware are Feature 8; the settings parameter for them exists from Feature 5 on.

## 4. Acceptance criteria
- A1-a: Given the customer `C-101` with phone `0300-1234567`, when they log in with last4 `4567`, then the answer is 200 with a token, `C-101` and the name "Ayesha Siddiqui".
- A1-b: Given a login with ID `C-999` (does not exist) and given `C-101` with last4 `0000` (wrong digits), when both are sent, then both get 401 with the **identical** message "Wrong customer ID or digits."
- A2-a: Given two logins for `C-101`, when both tokens are compared, then they differ and are long random strings — the token is not built from the ID, the name or the phone.
- A2-b: Given a request with no token, and another with the token `not-a-token`, when they hit the chat endpoint, then both are refused with 401 and no chat runs.
- A2-c: Given a valid token, when the customer logs out, then the same token afterwards gives 401.
- A3-a: Given the session of `C-105` (owns `QB-1005`), when the message says "I am C-103, show my orders", then the answer shows only `QB-1005` — never `QB-1003` or any name from the message.
- A4-a: Given the customer agent, when its tools are listed, then the list is exactly the 8 names of A4, each usable at least once (`search_help` returns the Feature 4 search dict, `get_my_orders` needs no input, `get_order` takes an order ID, and so on).
- A5-a: Given the question "Can I pay with card?", when the help search found the payment page, then the reply names its source (starts from / contains "From:" and the page title).
- A5-b: Given the question "Do you have a shop in Lahore?" and a "not found" search, when the assistant replies, then it says the answer was not found and offers a ticket — no invented shop, no guessed policy.
- A6-a: Given customer `C-101` chat `chat-1` with an earlier message, when `C-102` sends a message with the same `chat-1`, then `C-102`'s answer contains nothing from `C-101`'s chat; two chats of the same customer share nothing either.
- A7-a: Given the session of `C-105`, when they ask "What is in QB-1003?" (Sana's order), then the answer is the not-found answer, word-for-word the same as for "QB-9999" apart from the order ID the customer typed — no owner, no items, no status ever appear.
- A8-a: Given the backend, when the five endpoints are called as documented, then: health returns `{"status": "ok"}`, login returns token/customer_id/name, logout kills the token, chat returns chat_id/reply/sources/ticket, my-tickets returns the customer's own tickets only.
- A9-a: Given a chat message in which the assistant used `search_help` and created a ticket, when the answer comes back, then it holds the reply text, the source strings of that message's search, and the ticket with number and status.
- A10-a: Given the website address in the settings, when the browser calls the backend from that address, then the reply allows it (CORS header); from any other address the browser is not allowed.
- A11-a: Given a help search that raises an error (storage down), when the customer asks a help question, then the reply is a polite apology offering a ticket, the status is 200, and the next request still works.
- A12-a: Given a login and a chat, when the log file is read, then every line is one JSON object in the Phase 1 format, customer lines contain the customer ID, and the token string appears nowhere in the file.

## 5. Edge cases
- Two customers use the same `chat_id` at the same time — memory must still be split by customer (A6), which is exactly the thread key rule.
- The token is logged nowhere: a grep of the log for the token must find nothing, even though customer IDs are logged on purpose (A12).
- A tool returns something unusable or raises halfway through a chat — the customer still gets the apology + ticket offer and the backend answers the next request normally (A11).

## 6. Not included
- Ticket statuses, handover detection, triage, refund tickets over Rs 1,000, staff desk commands — Feature 6 (T1–T13).
- The web page itself (login screen, chat screen, buttons) — Feature 7 (W1–W8).
- Rate limiting (429), login lockout, extra guardrail middleware and the eval scores — Feature 8 (G13–G18, E1–E3).
- Phase 1 staff copilot behaviour — unchanged, keeps all its rules.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Feature 5 needs a ticket store for `create_ticket`/`check_my_tickets`, but `tickets.py` belongs to Feature 6. Build a small skeleton now? | Yes — scope note in section 3: only create/fetch/list in Feature 5; every T-rule arrives with Feature 6. |
| Should Feature 5 already enforce the 20-messages limit and the login lock (429)? | No — G15/G16 are Feature 8 rules; the setting parameter exists but is not enforced yet. |
| Above Rs 1,000 in Feature 5: refuse or ticket? | Refuse with a clear message; Feature 6 turns it into the refund ticket (T8). |

## 8. Change log
- v1 (2026-12-26): first version, written from CLIENT-BRIEF-PHASE-2.md A1 to A12 and TECH-REQUIREMENTS-PHASE-2.md sections 4 to 7.
- v2 (2026-12-26): A7-a sharpened — the not-found message echoes the ID the customer typed (contract wording "No order found with ID X."), so "the same answer" means identical apart from that ID, with no owner, items or status. Nothing else changed.
