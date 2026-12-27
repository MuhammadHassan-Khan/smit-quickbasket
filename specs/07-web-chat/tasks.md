# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.
> The assignment's minimum test for this feature is the browser checklist (tasks 5 to 11): tick every box by hand.

## Tests first (red)

- [x] 1 (W8): start `tests/test_web.py` with `test_W8a_the_web_page_has_no_secrets_only_our_backend_and_a_phone_viewport` — reads every file under `web/` for secrets and absolute URLs, then `GET /` through the app built with the `tests/fakes.py` model, then the phone viewport | Files: tests/test_web.py | Done when: it fails red, the other 187 tests still pass

## Then code (green)

- [x] 2 (W1 to W8): `web/index.html` — login with a clear error (W1), chat with "typing…" and a disabled Send (W2), sources under each answer (W3), ticket number + status badge (W4), My tickets with status and staff reply (W5), "Talk to a person" (W6), "New chat" and "Log out" (W7), relative `/api/...` calls only, session token in `sessionStorage`, phone viewport (W8) | Files: web/index.html | Done when: the file-scan and viewport parts of `test_W8a` pass
- [x] 3 (W8, serving): mount `web/` at `/` inside `create_app`, registered after the API routes so `/api/*` and `/docs` keep working; no signature change, no middleware | Files: copilot/api.py | Done when: `test_W8a` passes and the whole suite is green (Feature 6's `test_T13a` included)
- [ ] 4: README "How to run it" gains the web chat: start the backend, open `http://127.0.0.1:8000/` | Files: README.md | Done when: following those steps really opens the login screen

## Try it in the browser (the assignment's checklist — tick every box)

- [ ] 5 (W1): wrong ID or wrong digits → a clear error and no chat; C-101 / 4567 → the chat opens | Done when: both seen in the browser
- [ ] 6 (W2): ask a help question → "typing…" shows and Send is disabled while the answer comes; both are gone when it lands | Done when: seen in the browser
- [ ] 7 (W3): the answer's source page title(s) show under that answer, and only under it | Done when: seen in the browser
- [ ] 8 (W6, W4): press "Talk to a person" → a ticket number and its status show in the chat | Done when: seen in the browser
- [ ] 9 (W5): reply to that ticket from the staff desk (`python -m copilot.cli staff reply T-0001 "A person will call you"`) → the reply shows in My tickets; My tickets shows only this customer's tickets | Done when: seen in the browser
- [ ] 10 (W7): "New chat" starts a fresh conversation; "Log out" returns to the login screen; reloading after logout shows login, the chat is not reachable | Done when: seen in the browser
- [ ] 11 (W8): F12 → Sources: no key anywhere; every request goes to our own `127.0.0.1:8000`; the page works at phone size (375px / device toolbar) | Done when: seen in the browser

## Last

- [ ] 12: run `python -m pytest -q`, paste the result, set the spec status to Done | Done when: all tests green (Phase 1 and Features 4–6 included), spec/plan/tasks match the code
