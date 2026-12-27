# Spec: Customer web chat

- Feature: 07 Customer web chat
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
A customer opens one page in the browser — on a phone or a laptop — logs in with their customer ID, chats with the assistant, sees where every answer came from, sees their ticket number the moment one is created, can hand the chat to a real person with one button, reads their own tickets and the staff replies on them, and logs out. The page is dumb: it only talks to our backend, holds no secrets, and decides nothing about refunds, tickets or rules.

## 2. User stories
- As a customer, I type my customer ID and the last 4 phone digits and get straight into my chat — and a clear message when I get them wrong (W1).
- As a customer, I see the answer appear with a "typing…" note while the assistant works, and the Send button is off so I cannot send twice by accident (W2).
- As a customer, I see under each answer which help page it came from (W3).
- As a customer, when the assistant hands my problem to the team, I see the ticket number and its status right in the chat (W4).
- As a customer, I open "My tickets" and see my tickets with their status and what staff answered me — never anyone else's (W5).
- As a customer with a problem I want a person for, one button puts my chat into the team's hands (W6).
- As a customer, "New chat" gives me a clean conversation and "Log out" forgets my session on this device (W7).
- As the client, I want a page with no keys in it that only ever calls our backend, and that works on a phone-sized screen (W8).

## 3. Rules
- W1: A login screen asks for customer ID and the last 4 phone digits, and shows a clear message when the login fails.
- W2: A chat screen shows the conversation, a message box and a Send button. While the assistant works, the button is disabled and a "typing…" note shows.
- W3: Under each answer, the sources are shown.
- W4: When a ticket is created, the chat shows its number and status.
- W5: A "My tickets" view lists the customer's tickets with status and staff reply.
- W6: A "Talk to a person" button hands the chat to our team (reason `asked_for_human`).
- W7: A "New chat" button starts a fresh chat. A "Log out" button forgets the session.
- W8: The page has **no API keys or secrets** in it and only talks to our backend. It works on a phone-sized screen.

## 4. Acceptance criteria
- W1-a: Given the login screen, when the customer ID and last 4 digits are right, the chat opens; when they are wrong, a clear error message shows and no chat is shown.
- W2-a: Given a sent message, while the reply is coming, Send is disabled and a "typing…" note is visible; when the reply arrives, both go away and the reply is appended.
- W3-a: Given an answer with sources, the source titles are listed under that answer and only under that answer.
- W4-a: Given a reply that carries a ticket, the chat shows the ticket number and its status next to that answer.
- W5-a: Given the customer's tickets, "My tickets" lists each one's number, status and staff reply, and only the logged-in customer's.
- W6-a: Given the "Talk to a person" button, pressing it sends a hand-over message, the answer carries a ticket with reason `asked_for_human` (T5/T4 on the backend) and its number shows in the chat (W4).
- W7-a: Given an open chat, "New chat" starts a conversation with a fresh chat id (old messages are not resent), "Log out" clears the session and returns to the login screen; after logout the chat and tickets are not reachable without logging in again.
- W8-a: Given every file in `web/`, no API key, secret or internal instruction appears in any of them, every request goes to our own backend (no other host), and the page carries a phone viewport so it works on a small screen.

## 5. Edge cases
- Wrong login (W1): the error message is shown, the previous session (if any) is not kept.
- The reply has no sources (a tool answer, a hand-over): nothing is shown under the answer — never an empty "Sources:" line.
- A reply with no ticket (a plain help answer): no ticket badge is shown.
- Logout then back-button / reload: the session is gone; the login screen shows.
- Two tabs / reload mid-chat: the page never sends another customer's id — it only ever sends the session token it got at login (A3).
- The backend is down or answers 500: the customer sees a short "something went wrong" note, the page does not crash or hang on "typing…".

## 6. Not included
- The **staff** web page (ticket list, reply, approve/reject with a staff password) — a separate later item in the brief, not W1–W8.
- Uploading help pages from the website — later item in the brief.
- Deploying to free plans / going online — a later assignment item.
- Any rule decisions: refunds, ticket statuses, hand-over words and priorities stay in the backend (R/T rules). The page only displays what the backend returns.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Plain HTML/JS served by FastAPI, or Next.js? | Plain HTML/JS in `web/`, served by FastAPI itself — the brief offers both and TECH-REQUIREMENTS notes a page served by FastAPI needs no `FRONTEND_ORIGIN`. One server to start, same origin, no CORS, no build step. |
| What do the tests look like, when the rules are about a browser? | Both: the assignment's checklist lives in `specs/07-web-chat/tasks.md` and is ticked by hand in the browser (it is the required minimum), plus automated tests for what a test can really check (W8: no secrets in any `web/` file, only our own backend is called, the phone viewport, the page is served). |
| How does the "Talk to a person" button hand over? | It sends an ordinary chat message asking for a person; the backend's hand-over rules (T4/T5) create the ticket with `asked_for_human` — the page never invents reasons or tickets itself. |

## 8. Change log
- v1 (2026-12-27): first version, written from CLIENT-BRIEF-PHASE-2.md W1 to W8, TECH-REQUIREMENTS-PHASE-2.md (web folder, `FRONTEND_ORIGIN`, `create_app`) and the Feature 7 assignment section.
