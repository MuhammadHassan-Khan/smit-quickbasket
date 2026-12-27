# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. What we build

One plain HTML/JS page, `web/index.html` (style and script inside it — no build step, no framework, no second server), **served by FastAPI itself at `/`**: `create_app` mounts the folder after its API routes, so the page and the backend are same-origin and `FRONTEND_ORIGIN`/CORS never enters the picture (TECH-REQUIREMENTS notes a FastAPI-served page does not need it). The page only ever calls our own backend with relative `/api/...` paths and the session token it got from login (kept in `sessionStorage`, forgotten on Log out). It decides nothing: reasons, priorities, ticket statuses and refund rules all stay in the backend — the page displays what the replies return (A9 shapes). Nothing new is installed: `StaticFiles` ships with FastAPI.

## 2. Files

| File | Change | What for |
|---|---|---|
| `web/index.html` | New | The whole page: W1 login + error, W2 chat with "typing…" and disabled Send, W3 sources under each answer, W4 ticket number + status badge, W5 My tickets, W6 "Talk to a person", W7 "New chat" / "Log out", W8 relative calls only, phone viewport, no secrets |
| `copilot/api.py` | Changed (small) | One mount: serve `web/` at `/`, registered **after** the API routes. No signature change, no middleware (Feature 8 owns middleware order) |
| `tests/test_web.py` | New | `test_W8a…`: no secret/foreign host in any `web/` file, `GET /` serves the page, phone viewport present |
| `README.md` | Changed (small) | "How to run it" gains the web-chat steps (the assignment's done-when) |
| `specs/07-web-chat/tasks.md` | New | The tasks below plus the assignment's browser checklist, ticked by hand |

## 3. What the page may call (existing endpoints only — none change)

| Page action | Backend call | The page uses |
|---|---|---|
| Log in (W1) | `POST /api/login {customer_id, last4}` | `token` (sessionStorage), `name` for a greeting |
| Send a message / "Talk to a person" (W2, W6) | `POST /api/chat {chat_id, message}` + `Authorization: Bearer` | `reply`, `sources`, `ticket {ticket_id, status}` |
| My tickets (W5) | `GET /api/tickets` + Bearer | `tickets[]`: number, status, summary, staff reply |
| Log out (W7) | `POST /api/logout` + Bearer | forgets the token, shows login |
| New chat (W7) | — (no call) | a fresh `chat_id`, cleared message list |

The customer ID shown after login comes from the login response — never from anything the customer types into the chat (A3).

## 4. Tests

| Test | Rule | File |
|---|---|---|
| `test_W8a_the_web_page_has_no_secrets_only_our_backend_and_a_phone_viewport` | W8-a | tests/test_web.py |

Three phases in one test (one acceptance criterion): (1) every file under `web/` is read — no key/secret pattern (`AIza`, `GOOGLE_API_KEY`, `PINECONE`, `pcsk_`, `sk-`, `QB-SECRET-7731`, `api_key`) and no absolute `http(s)://` URL at all, so only relative same-origin calls are possible; (2) `GET /` through the app (fakes from `tests/test_api.py`, no key, no network) returns the page; (3) the page carries a phone viewport meta tag. W1–W7 are browser behaviour: the assignment makes the **checklist in `tasks.md`** their test (spec §7), ticked by hand.

## 5. By-hand try it (browser)

The checklist is tasks 5–11 in `tasks.md`, straight from the assignment's "Try it" plus W1/W2/W7: wrong login message, C-101/4567 login, a help question with sources, "typing…", "Talk to a person" → ticket number, staff reply from the terminal → shows in My tickets, New chat, Log out, F12 Sources shows no key, 375px screen works.

## 6. Risks and how they are handled

- **Mount order:** a mount at `/` swallows everything if it is registered first — it goes **after** the API routes so `/api/*`, `/docs` and `/openapi.json` keep working. Feature 6's `test_T13a` lists the app's routes: a Starlette `Mount` has no HTTP methods, so it adds nothing to that list — run the whole suite right after the mount lands.
- **Missing folder:** the static directory must exist before `create_app` runs, or Starlette refuses to start — `web/index.html` and the mount land in the same change. The directory is resolved from the file's own path, not the working directory.
- **No new dependency, no new setting, no signature change** — the only edits outside `web/` are one mount line and the README.
- **The browser try-it uses the real Gemini** (a handful of calls, as in Feature 6); pytest never does.
- **W8 is enforced twice:** the test forbids secrets in the files, the assignment's F12 step confirms it in the running page.

## 7. Decisions recorded

- Plain HTML/JS served by FastAPI (not Next.js) — spec §7.
- Tests = browser checklist (assignment minimum) + one pytest test for what pytest can check — spec §7.
- The "Talk to a person" button sends an ordinary message; T4/T5 on the backend make the ticket — spec §7.
- Not included: staff web page, uploads, deployment (spec §6) — none of them are W1–W8.
