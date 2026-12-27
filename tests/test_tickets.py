"""Feature 6 tests: tickets, handover and staff desk (T1 to T13, X3, X4).

No Gemini, no network, no key: the model is the Phase 1 scripted fake (with
scripted structured replies for triage), the desk is SQLite on ``tmp_path`` or
``":memory:"``, the store reads the real data folder read-only. Imports from
copilot.tickets / copilot.store / copilot.api sit inside each test on purpose:
until the code task the names do not exist and every test must fail on its own
instead of breaking the collection of the whole suite.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.fakes import FakeChatModel, fake_embeddings, memory_qdrant

ROOT = Path(__file__).resolve().parent.parent
HELP_FOLDER = str(ROOT / "data" / "help")
CUSTOMERS_FILE = str(ROOT / "data" / "customers.json")
DATA_DIR = str(ROOT / "data")
ORIGIN = "http://localhost:3000"
TODAY = "2026-12-21"

# The delivered C-101 order: fresh milk F-102, 2 x Rs 260 = Rs 520 (assignment).
MILK_ORDER = "QB-1001"
MILK_SKU = "F-102"
MILK_AMOUNT = 520
# The delivered C-103 order: electric kettle E-401, Rs 6,500 (assignment).
KETTLE_ORDER = "QB-1003"
KETTLE_SKU = "E-401"
KETTLE_AMOUNT = 6500


def _desk(db_path: str = ":memory:", log_path: str | Path | None = None) -> Any:
    from copilot.tickets import TicketDesk

    return TicketDesk(db_path, log_path=log_path)


def _store(db_path: str | None = None) -> Any:
    from copilot.store import Store

    return Store(data_dir=DATA_DIR, today=TODAY, db_path=db_path)


def _customers() -> dict[str, Any]:
    from copilot.customer_agent import load_customers

    return load_customers(CUSTOMERS_FILE)


def _triage(**overrides: Any) -> Any:
    """A scripted triage result; tests override one field at a time."""
    from copilot.triage import TicketTriage

    fields = {
        "category": "refund",
        "priority": "normal",
        "language": "english",
        "order_id": None,
        "summary": "Kettle stopped working",
        "needs_human": False,
    }
    fields.update(overrides)
    return TicketTriage(**fields)


def _tool_answer(customer_id: str, tool: str, **args: Any) -> Any:
    """Run one tool through the customer agent and return the tool's JSON answer."""
    from langchain_core.messages import ToolMessage

    from copilot.customer_agent import CustomerContext, build_customer_agent

    model = FakeChatModel(
        replies=[
            {"tool": tool, "args": args},
            "Here is the answer.",
        ]
    )
    agent = build_customer_agent(model, _store(), _desk(), _search(), _customers())
    state = agent.invoke(
        {"messages": [("human", f"run {tool}")]},
        config={"configurable": {"thread_id": f"{customer_id}:chat-1"}},
        context=CustomerContext(customer_id=customer_id),
    )
    tool_results = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert tool_results, f"{tool} never ran"
    return json.loads(str(tool_results[-1].content))


def _search() -> Any:
    from copilot.knowledge import HelpSearch

    return HelpSearch(memory_qdrant(), fake_embeddings())


def _app(tmp_path: Path, *, model: Any | None = None) -> tuple[TestClient, Any, Any]:
    """Build (client, desk, log_path) from create_app with fakes passed in."""
    from copilot.api import create_app
    from copilot.customer_agent import load_customers
    from copilot.knowledge import HelpSearch, build_index
    from copilot.store import Store
    from copilot.tickets import TicketDesk

    client_qdrant = memory_qdrant()
    embeddings = fake_embeddings()
    build_index(client_qdrant, embeddings, folder=HELP_FOLDER)

    desk = TicketDesk(str(tmp_path / "tickets.db"))
    log_path = tmp_path / "copilot.jsonl"
    app = create_app(
        model=model or FakeChatModel(replies=["Hello!"]),
        store=Store(data_dir=DATA_DIR, today=TODAY, db_path=str(tmp_path / "tickets.db")),
        desk=desk,
        search=HelpSearch(client_qdrant, embeddings),
        customers=load_customers(CUSTOMERS_FILE),
        log_path=str(log_path),
        frontend_origin=ORIGIN,
        max_messages=None,
    )
    return TestClient(app), desk, log_path


def _login(client: TestClient, customer_id: str = "C-101", last4: str = "4567") -> dict[str, str]:
    response = client.post("/api/login", json={"customer_id": customer_id, "last4": last4})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


# --- T1 and X3: one database file, survives a restart ------------------------
def test_T1a_tickets_and_refunds_live_in_the_settings_database(tmp_path: Path) -> None:
    """T1-a: a ticket and a paid refund are both in the SQLite file and still there after reopening it."""
    db = str(tmp_path / "tickets.db")

    desk = _desk(db)
    created = desk.create(customer_id="C-101", reason="not_found", summary="Where is my order?")
    assert created["ok"] is True

    store = _store(db)
    paid = store.issue_refund(MILK_ORDER, MILK_SKU, "expired")
    assert paid["ok"] is True and paid["amount"] == MILK_AMOUNT

    # "restart": fresh objects on the same file
    again_desk = _desk(db)
    again_store = _store(db)

    ticket = again_desk.get(created["ticket_id"])
    assert ticket is not None
    assert ticket["summary"] == "Where is my order?"
    assert [r["refund_id"] for r in again_store.list_refunds()] == ["RF-0001"]


# --- T2: the shape of one ticket ---------------------------------------------
def test_T2a_a_ticket_carries_every_field() -> None:
    """T2-a: every field of T2 exists, refund tickets carry SKU and amount, bad summaries are refused."""
    desk = _desk()

    created = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle not working, want a refund",
        category="refund",
        order_id=KETTLE_ORDER,
        chat_summary="note " * 200,  # far over 500: cut, never rejected
        refund={"sku": KETTLE_SKU, "amount": KETTLE_AMOUNT, "refund_reason": "not_working"},
    )
    assert created["ok"] is True and created["ticket_id"] == "T-0001"

    ticket = desk.get("T-0001")
    assert ticket is not None
    for field in (
        "ticket_id", "customer_id", "order_id", "category", "priority", "status",
        "reason", "summary", "chat_summary", "created_at", "updated_at",
        "staff_reply", "internal_note", "refund_sku", "refund_amount", "refund_reason",
    ):
        assert field in ticket, f"{field} is missing from the ticket"
    assert ticket["priority"] == "high"  # higher of refund_review and nothing given
    assert ticket["status"] == "open"
    assert len(ticket["chat_summary"]) <= 500
    assert ticket["refund_sku"] == KETTLE_SKU
    assert ticket["refund_amount"] == KETTLE_AMOUNT

    too_long = desk.create(customer_id="C-101", reason="not_found", summary="x" * 201)
    assert too_long["ok"] is False and "error" in too_long
    empty = desk.create(customer_id="C-101", reason="not_found", summary="")
    assert empty["ok"] is False


# --- T3: status changes -------------------------------------------------------
def test_T3a_status_moves_follow_the_table() -> None:
    """T3-a: only the moves of the T3 table are accepted; closed is final; unknown tickets are refused."""
    desk = _desk()
    ticket_id = desk.create(customer_id="C-101", reason="not_found", summary="help")["ticket_id"]

    assert desk.set_status(ticket_id, "in_progress") == {"ok": True}
    assert desk.set_status(ticket_id, "closed")["ok"] is False  # in_progress cannot go straight to closed
    assert desk.set_status(ticket_id, "bogus")["ok"] is False
    assert desk.set_status("T-9999", "resolved")["ok"] is False

    assert desk.set_status(ticket_id, "resolved") == {"ok": True}
    assert desk.set_status(ticket_id, "closed") == {"ok": True}
    assert desk.set_status(ticket_id, "in_progress")["ok"] is False  # closed is final


# --- T5: hand-over detection --------------------------------------------------
def test_T5a_handover_phrases_match_and_humanity_does_not() -> None:
    """T5-a: every T5 phrase matches with capitals/extra spaces, safety beats legal, 'humanity' does not match."""
    from copilot.tickets import detect_handover

    people = [
        "I want to talk to a human",
        "TALK TO A HUMAN",
        "a   real   person please",
        "Talk to someone",
        "please talk to a person",
        "customer care",
        "I need a manager",
        "mujhe agent se baat karni hai",
        "insaan se baat karo",
        "kisi se baat",
        "banday se baat",
    ]
    for text in people:
        assert detect_handover(text) == "asked_for_human", text

    assert detect_handover("This is humanity, be kind") is None
    assert detect_handover("The kettle gave a shock and smoke came out") == "safety"
    assert detect_handover("I will take this to court") == "legal"
    assert detect_handover("shock and court together") == "safety"  # safety is checked first
    assert detect_handover("Where is my order?") is None


# --- T7: one open ticket per issue ---------------------------------------------
def test_T7a_one_open_ticket_per_issue() -> None:
    """T7-a: a second hand-over about the same order (or same reason) returns the same number with a note."""
    desk = _desk()

    first = desk.create(customer_id="C-101", reason="not_found", summary="delivery fee question")
    second = desk.create(customer_id="C-101", reason="not_found", summary="delivery fee question again")
    assert second["existing"] is True
    assert second["ticket_id"] == first["ticket_id"]
    note = desk.get(first["ticket_id"])["internal_note"]
    assert note and "again" in note

    # a different reason (no order) is a different issue
    other = desk.create(customer_id="C-101", reason="asked_for_human", summary="call me")
    assert other["ticket_id"] != first["ticket_id"]

    # with an order, the order decides: same order, any reason, one ticket
    order_first = desk.create(customer_id="C-103", reason="not_found", summary="kettle late", order_id=KETTLE_ORDER)
    order_second = desk.create(customer_id="C-103", reason="asked_for_human", summary="kettle late", order_id=KETTLE_ORDER)
    assert order_second["existing"] is True
    assert order_second["ticket_id"] == order_first["ticket_id"]
    other_order = desk.create(customer_id="C-103", reason="not_found", summary="other", order_id="QB-1004")
    assert other_order["ticket_id"] != order_first["ticket_id"]

    # once resolved the same issue may open a new ticket
    desk.set_status(first["ticket_id"], "resolved")
    third = desk.create(customer_id="C-101", reason="not_found", summary="delivery fee question")
    assert third["ticket_id"] != first["ticket_id"]
