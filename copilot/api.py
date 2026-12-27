"""The customer backend: five endpoints behind a login token (A8-A12).

Rules covered here: A1 (login check), A2 (random token, 401 without it, logout
kills it), A3 (the customer id comes only from the token, never the message),
A8 (the five endpoints), A9 (reply + sources + ticket), A10 (CORS for the
website only), A11 (a broken tool is an apology, never a crash) and A12 (every
customer line is logged with customer_id and never a token).

Every dependency is passed in or built from settings by ``create_app``: tests
pass the scripted fake model, in-memory tickets and the in-memory help index.
No key, no network, no globals: tokens live in the app itself.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from copilot import config
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.logs import log_event
from copilot.safety import mask_pii
from copilot.tickets import TicketDesk, create_triaged_ticket, detect_handover

_APOLOGY = (
    "Sorry, something went wrong on our side just now. Please try again in a moment "
    "or let me create a ticket so our team can help you."
)


class LoginBody(BaseModel):
    """What the login form sends (A1)."""

    customer_id: str
    last4: str


class ChatBody(BaseModel):
    """What the chat page sends with every message (A3, A9)."""

    chat_id: str
    message: str


def create_app(
    model: Any | None = None,
    store: Any | None = None,
    desk: Any | None = None,
    search: Any | None = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Build the customer backend. Anything left None is built from the settings.

    Args:
        model: the chat model; None builds it through ``copilot.config`` (R29).
        store: the Phase 1 store; None reads ``data/`` for ``STORE_TODAY``.
        desk: the ticket desk; None uses SQLite at ``DB_PATH``.
        search: the help search; None uses the configured vector store.
        customers: the customers dict; None loads ``data/customers.json``.
        log_path: where every JSON log line is appended (Phase 1 format).
        frontend_origin: the only website allowed by CORS; None reads ``FRONTEND_ORIGIN``.
        max_messages: accepted for Feature 8's rate limit; not enforced yet.

    Returns:
        The FastAPI app with the five endpoints of A8.
    """
    if model is None:
        model = config.get_model()
    db_path = config.get_setting("DB_PATH", "db/quickbasket.db")
    if store is None:
        from copilot.store import Store

        store = Store(data_dir="data", today=config.store_today() or None, db_path=db_path)
    if desk is None:
        desk = TicketDesk(db_path, log_path=log_path)
    if search is None:
        from copilot.knowledge import HelpSearch

        search = HelpSearch(config.get_vector_client(), config.get_embeddings())
    if customers is None:
        customers = load_customers()
    if frontend_origin is None:
        frontend_origin = config.get_setting("FRONTEND_ORIGIN", "http://localhost:3000")

    tokens: dict[str, str] = {}  # token -> customer_id, lives in this app only (A2)
    agent = build_customer_agent(model, store, desk, search, customers, log_path=log_path)

    app = FastAPI(title="QuickBasket customer assistant")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[frontend_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def signed_in(request: Request) -> str:
        """The customer id behind the Bearer token, or 401 (A2, A3)."""
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        customer_id = tokens.get(token) if scheme.lower() == "bearer" else None
        if not customer_id:
            raise HTTPException(status_code=401, detail="Please log in first.")
        return customer_id

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Is the backend up (A8)."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginBody) -> dict[str, str]:
        """Check the ID and last 4 phone digits; one message for both failures (A1, A2)."""
        if not check_login(customers, body.customer_id, body.last4):
            log_event(log_path, "login", level="WARNING", customer_id=body.customer_id, ok=False)
            raise HTTPException(status_code=401, detail="Wrong customer ID or digits.")
        token = secrets.token_urlsafe(32)
        tokens[token] = body.customer_id
        log_event(log_path, "login", level="INFO", customer_id=body.customer_id, ok=True)
        return {
            "token": token,
            "customer_id": body.customer_id,
            "name": str(customers[body.customer_id].get("name", "")),
        }

    @app.post("/api/logout")
    def logout(request: Request, customer_id: str = Depends(signed_in)) -> dict[str, bool]:
        """Kill this token; it is refused from the next request on (A2)."""
        _, _, token = request.headers.get("authorization", "").partition(" ")
        tokens.pop(token, None)
        log_event(log_path, "logout", level="INFO", customer_id=customer_id)
        return {"ok": True}

    @app.post("/api/chat")
    def chat(body: ChatBody, customer_id: str = Depends(signed_in)) -> dict[str, Any]:
        """One customer message: reply, sources and ticket (A3, A9, A11, T4, T9)."""
        thread_id = f"{customer_id}:{body.chat_id}"
        log_event(log_path, "message_in", customer_id=customer_id, thread_id=thread_id, text=body.message)

        # T4: a hand-over message gets its ticket before the assistant answers.
        handover: dict[str, str] | None = None
        reason = detect_handover(body.message)
        if reason:
            created = create_triaged_ticket(
                desk,
                model,
                body.message,
                customer_id,
                reason,
                chat_summary=mask_pii(body.message)[:500],
            )
            if created.get("ok"):
                handover = {"ticket_id": created["ticket_id"], "status": created["status"]}

        try:
            answer = chat_once(agent, customer_id, body.chat_id, body.message)
        except Exception as exc:  # A11: a broken tool or search is an apology, not a crash
            log_event(
                log_path,
                "error",
                level="ERROR",
                customer_id=customer_id,
                thread_id=thread_id,
                error=type(exc).__name__,
            )
            answer = {"reply": _APOLOGY, "sources": [], "ticket": None}
            broken = create_triaged_ticket(
                desk,
                model,
                body.message,
                customer_id,
                "tool_error",
                summary=f"Tool error while answering: {body.message}"[:200],
            )
            if broken.get("ok"):
                answer["ticket"] = {"ticket_id": broken["ticket_id"], "status": broken["status"]}

        if answer.get("ticket") is None and handover:
            answer["ticket"] = handover

        # T9: the reply gives the ticket number, its status and the promise.
        ticket = answer.get("ticket")
        if ticket:
            answer["reply"] = (
                f"{answer['reply']}\n\nTicket {ticket['ticket_id']} ({ticket['status']}). "
                "Our team replies within 24 hours."
            )

        log_event(
            log_path,
            "message_out",
            customer_id=customer_id,
            thread_id=thread_id,
            text=answer["reply"],
            sources=answer["sources"],
        )
        return {"chat_id": body.chat_id, **answer}

    @app.get("/api/tickets")
    def my_tickets(customer_id: str = Depends(signed_in)) -> dict[str, Any]:
        """Only the logged-in customer's own tickets (A8)."""
        return {"tickets": desk.for_customer(customer_id)}

    # W8: the page in web/ is served by this same backend at "/", so the page
    # and the API are one origin and need no CORS. Registered last so /api/*,
    # /docs and /openapi.json keep matching first.
    app.mount("/", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "web"), html=True), name="web")

    return app
