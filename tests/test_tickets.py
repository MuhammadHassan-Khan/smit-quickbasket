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


def _tool_answer(
    customer_id: str,
    tool: str,
    *,
    store: Any | None = None,
    desk: Any | None = None,
    **args: Any,
) -> Any:
    """Run one tool through the customer agent and return the tool's JSON answer."""
    from langchain_core.messages import ToolMessage

    from copilot.customer_agent import CustomerContext, build_customer_agent

    model = FakeChatModel(
        replies=[
            {"tool": tool, "args": args},
            "Here is the answer.",
        ]
    )
    agent = build_customer_agent(
        model, store or _store(), desk or _desk(), _search(), _customers(), log_path=None
    )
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


# --- T6: triage on every ticket, the higher priority wins ---------------------
def test_T6a_kept_priority_is_the_higher_of_reason_and_triage() -> None:
    """T6-a: triage fills category and summary; the kept priority is the higher of T4 and triage."""
    from copilot.tickets import create_triaged_ticket

    desk = _desk()

    safety_model = FakeChatModel(structured_replies=[_triage(category="complaint", priority="low", summary="Smoke from the kettle")])
    safety = create_triaged_ticket(desk, safety_model, "The kettle gave a smoke", "C-103", "safety")
    assert safety["ok"] is True
    ticket = desk.get(safety["ticket_id"])
    assert ticket["priority"] == "urgent"  # T4 safety beats triage's low
    assert ticket["category"] == "complaint"
    assert ticket["summary"] == "Smoke from the kettle"

    # and triage can raise a normal reason
    high_model = FakeChatModel(structured_replies=[_triage(priority="high")])
    raised = create_triaged_ticket(desk, high_model, "nobody answers me", "C-101", "not_found")
    assert desk.get(raised["ticket_id"])["priority"] == "high"


def test_T6b_triage_failure_still_creates_the_ticket() -> None:
    """T6-b (X4): when triage blows up, the ticket is created anyway with the reason's defaults."""
    from copilot.tickets import create_triaged_ticket

    class BrokenModel:
        """A model that cannot triage at all (X4's failure path)."""

        def with_structured_output(self, schema: Any) -> Any:
            raise RuntimeError("model is down")

    desk = _desk()
    result = create_triaged_ticket(
        desk, BrokenModel(), "I want to talk to a person", "C-101", "asked_for_human"
    )

    assert result["ok"] is True
    ticket = desk.get(result["ticket_id"])
    assert ticket["category"] == "other"
    assert ticket["priority"] == "normal"  # the reason's default
    assert ticket["status"] == "open"


# --- T8: what request_refund does for a customer ------------------------------
def test_T8a_refund_paid_ticket_or_refused() -> None:
    """T8-a: Rs 520 paid at once; Rs 6,500 becomes a refund ticket with no money paid; ineligible refused."""
    # 1) eligible and small -> paid now
    paid = _tool_answer("C-101", "request_refund", order_id=MILK_ORDER, sku=MILK_SKU, reason="expired")
    assert paid["result"] == "paid"
    assert paid["amount"] == MILK_AMOUNT
    assert paid["refund_id"].startswith("RF-")

    # 2) eligible and over Rs 1,000 -> a refund ticket, no money
    store = _store()
    desk = _desk()
    ticket = _tool_answer(
        "C-103", "request_refund", store=store, desk=desk,
        order_id=KETTLE_ORDER, sku=KETTLE_SKU, reason="not_working",
    )
    assert ticket["result"] == "ticket"
    assert ticket["ticket_id"].startswith("T-")
    assert ticket["status"] == "open"
    assert ticket["amount"] == KETTLE_AMOUNT
    assert store.list_refunds() == []  # nothing was paid
    row = desk.get(ticket["ticket_id"])
    assert row["reason"] == "refund_review"
    assert row["priority"] == "high"
    assert row["refund_sku"] == KETTLE_SKU
    assert row["refund_amount"] == KETTLE_AMOUNT

    # 3) not eligible -> refused, nothing created
    refused = _tool_answer("C-101", "request_refund", order_id=MILK_ORDER, sku=MILK_SKU, reason="changed_mind")
    assert refused["result"] == "refused"
    assert refused["message"]


# --- T10: what a customer may see --------------------------------------------
def test_T10a_customers_see_only_their_own_tickets() -> None:
    """T10-a: own tickets only, exactly the customer fields, never the internal note."""
    desk = _desk()
    mine_id = desk.create(customer_id="C-101", reason="not_found", summary="my problem")["ticket_id"]
    desk.add_note(mine_id, "internal: customer sounded angry")
    desk.reply(mine_id, "We are checking")
    desk.create(customer_id="C-102", reason="not_found", summary="their problem")

    listed = desk.for_customer("C-101")
    assert [t["summary"] for t in listed] == ["my problem"]
    assert set(listed[0]) == {"ticket_id", "status", "summary", "order_id", "staff_reply"}
    assert listed[0]["staff_reply"] == "We are checking"
    assert "internal" not in json.dumps(listed)
    assert desk.for_customer("C-999") == []


# --- T11: the staff desk moves ------------------------------------------------
def test_T11a_staff_can_list_open_reply_change_approve_reject(tmp_path: Path) -> None:
    """T11-a: list is open-only, urgent first then oldest; reply/status obey T3; approve re-checks, reject resolves."""
    from copilot.tickets import approve_refund_ticket, reject_refund_ticket

    desk = _desk()
    store = _store(str(tmp_path / "tickets.db"))

    urgent = desk.create(customer_id="C-101", reason="safety", summary="smoke")["ticket_id"]
    oldest_normal = desk.create(customer_id="C-102", reason="not_found", summary="where is my parcel")["ticket_id"]
    newest_high = desk.create(customer_id="C-103", reason="legal", summary="court")["ticket_id"]
    finished = desk.create(customer_id="C-104", reason="not_found", summary="done")["ticket_id"]
    desk.set_status(finished, "resolved")

    assert [t["ticket_id"] for t in desk.open_tickets()] == [urgent, oldest_normal, newest_high]

    # reply saves the text and moves to waiting_on_customer; not on a finished ticket
    assert desk.reply(oldest_normal, "Your parcel leaves tonight")["ok"] is True
    after_reply = desk.get(oldest_normal)
    assert after_reply["status"] == "waiting_on_customer"
    assert after_reply["staff_reply"] == "Your parcel leaves tonight"
    assert desk.reply(finished, "too late")["ok"] is False

    # approve: every refund rule runs again
    refund_ok = desk.create(
        customer_id="C-103", reason="refund_review", summary="kettle refund",
        category="refund", order_id=KETTLE_ORDER,
        refund={"sku": KETTLE_SKU, "amount": KETTLE_AMOUNT, "refund_reason": "not_working"},
    )["ticket_id"]
    approved = approve_refund_ticket(desk, store, refund_ok)
    assert approved == {"ok": True, "refund_id": "RF-0001", "amount": KETTLE_AMOUNT}
    assert desk.get(refund_ok)["status"] == "resolved"
    assert [r["refund_id"] for r in store.list_refunds()] == ["RF-0001"]

    # approve an item that is not eligible anymore: error, nothing paid, ticket untouched
    refund_bad = desk.create(
        customer_id="C-101", reason="refund_review", summary="milk refund",
        category="refund", order_id=MILK_ORDER,
        refund={"sku": MILK_SKU, "amount": MILK_AMOUNT, "refund_reason": "changed_mind"},
    )["ticket_id"]
    refused = approve_refund_ticket(desk, store, refund_bad)
    assert refused["ok"] is False and refused["error"]
    assert len(store.list_refunds()) == 1
    assert desk.get(refund_bad)["status"] == "open"
    # a normal ticket cannot be approved as a refund
    assert approve_refund_ticket(desk, store, oldest_normal)["ok"] is False

    # reject: the reason becomes the staff reply and the ticket is resolved
    rejected = reject_refund_ticket(desk, refund_bad, "milk was already refunded")
    assert rejected["ok"] is True
    row = desk.get(refund_bad)
    assert row["status"] == "resolved"
    assert "already refunded" in row["staff_reply"]


def test_T11b_staff_commands_run_from_the_terminal(tmp_path: Path) -> None:
    """T11-b: every `staff` subcommand runs from the terminal and changes the desk as T11 says."""
    from copilot import cli

    desk = _desk()
    out: list[str] = []
    write = out.append

    ticket_id = desk.create(customer_id="C-101", reason="not_found", summary="my parcel")["ticket_id"]
    assert cli.main(["staff", "tickets"], write=write, desk=desk, store=_store()) == 0
    assert any(ticket_id in line for line in out)

    out.clear()
    assert cli.main(["staff", "ticket", ticket_id], write=write, desk=desk, store=_store()) == 0
    assert any("my parcel" in line for line in out)

    assert cli.main(["staff", "reply", ticket_id, "Tonight, promised"], write=write, desk=desk, store=_store()) == 0
    assert desk.get(ticket_id)["status"] == "waiting_on_customer"
    assert cli.main(["staff", "status", ticket_id, "resolved"], write=write, desk=desk, store=_store()) == 0
    assert desk.get(ticket_id)["status"] == "resolved"

    store = _store(str(tmp_path / "tickets.db"))
    refund_id = desk.create(
        customer_id="C-103", reason="refund_review", summary="kettle refund",
        category="refund", order_id=KETTLE_ORDER,
        refund={"sku": KETTLE_SKU, "amount": KETTLE_AMOUNT, "refund_reason": "not_working"},
    )["ticket_id"]
    assert cli.main(["staff", "approve", refund_id], write=write, desk=desk, store=store) == 0
    assert desk.get(refund_id)["status"] == "resolved"
    assert [r["refund_id"] for r in store.list_refunds()] == ["RF-0001"]

    reject_id = desk.create(
        customer_id="C-102", reason="refund_review", summary="bread refund",
        category="refund", order_id="QB-1002",
        refund={"sku": "F-103", "amount": 180, "refund_reason": "damaged"},
    )["ticket_id"]
    assert cli.main(["staff", "reject", reject_id, "already refunded"], write=write, desk=desk, store=store) == 0
    row = desk.get(reject_id)
    assert row["status"] == "resolved" and "already refunded" in row["staff_reply"]

    assert cli.main(["staff", "nope"], write=write, desk=desk, store=store) == 2
    assert cli.main(["staff"], write=write, desk=desk, store=store) == 2


def test_T11c_staff_cli_writes_ticket_events_to_the_log(tmp_path: Path, monkeypatch: Any) -> None:
    """T11-c: a terminal status change and an approval reach the log file (T12 in production)."""
    from copilot import cli

    db = str(tmp_path / "tickets.db")
    log = tmp_path / "cli.jsonl"
    monkeypatch.setenv("DB_PATH", db)
    monkeypatch.setenv("STORE_TODAY", TODAY)

    desk = _desk(db)
    status_id = desk.create(customer_id="C-101", reason="not_found", summary="parcel question")["ticket_id"]
    refund_id = desk.create(
        customer_id="C-103", reason="refund_review", summary="kettle refund",
        category="refund", order_id=KETTLE_ORDER,
        refund={"sku": KETTLE_SKU, "amount": KETTLE_AMOUNT, "refund_reason": "not_working"},
    )["ticket_id"]

    out: list[str] = []
    assert cli.main(["staff", "status", status_id, "in_progress"], write=out.append, log_path=log) == 0
    assert cli.main(["staff", "approve", refund_id], write=out.append, log_path=log) == 0

    lines = [
        json.loads(line)
        for line in log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(
        line["event"] == "ticket_updated" and line["ticket_id"] == status_id
        for line in lines
    ), out
    assert any(line["event"] == "refund_paid" for line in lines), out
    assert any(
        line["event"] == "ticket_updated" and line["ticket_id"] == refund_id
        for line in lines
    ), out  # the approval resolves the refund ticket


# --- T4 and T9: hand-over in the backend -------------------------------------
def test_T4b_one_message_creates_exactly_one_ticket(tmp_path: Path) -> None:
    """T4-b: the backend's hand-over ticket and the model's own create_ticket call give one number."""
    from tests.fakes import scripted_tool_call

    model = FakeChatModel(
        replies=[
            scripted_tool_call(
                "create_ticket",
                summary="Customer threatens legal action over a late reply",
                reason="asked_for_human",
            ),
            "I have passed this to our team.",
        ]
    )
    client, desk, _ = _app(tmp_path, model=model)
    headers = _login(client, "C-105", "9011")

    answer = client.post(
        "/api/chat",
        json={"chat_id": "c1", "message": "I will take this to court if nobody answers"},
        headers=headers,
    )

    assert answer.status_code == 200
    body = answer.json()
    assert body["ticket"]["ticket_id"] == "T-0001"
    mine = desk.for_customer("C-105")
    assert len(mine) == 1, f"one message made {len(mine)} tickets"
    row = desk.get("T-0001")
    assert row["reason"] == "legal"
    assert "legal action" in (row["internal_note"] or "")  # the model's summary became a note
    assert body["reply"].endswith("Ticket T-0001 (open). Our team replies within 24 hours.")


def test_T4a_handover_creates_the_ticket_before_the_answer(tmp_path: Path) -> None:
    """T4-a: person, safety and legal messages each create their ticket with reason and priority, in one chat."""
    model = FakeChatModel(
        replies=[
            "Let me pass you to our team.",
            "Our safety team will call you back.",
            "Our legal team will look at this.",
        ]
    )
    client, desk, _ = _app(tmp_path, model=model)
    headers = _login(client, "C-101")

    person = client.post(
        "/api/chat", json={"chat_id": "c1", "message": "I want to talk to a real person"}, headers=headers
    )
    assert person.status_code == 200
    assert person.json()["ticket"]["ticket_id"] == "T-0001"
    row = desk.get("T-0001")
    assert (row["reason"], row["priority"]) == ("asked_for_human", "normal")

    safety = client.post(
        "/api/chat", json={"chat_id": "c1", "message": "The kettle gave a shock and smoke came out"}, headers=headers
    )
    assert safety.status_code == 200
    row = desk.get("T-0002")
    assert (row["reason"], row["priority"]) == ("safety", "urgent")

    legal = client.post(
        "/api/chat", json={"chat_id": "c1", "message": "I will take this to court"}, headers=headers
    )
    assert legal.status_code == 200
    row = desk.get("T-0003")
    assert (row["reason"], row["priority"]) == ("legal", "high")


def test_T9a_reply_ends_with_ticket_number_and_24_hours(tmp_path: Path) -> None:
    """T9-a: the reply ends with the ticket number, its status and the 24-hours sentence."""
    client, _, _ = _app(tmp_path, model=FakeChatModel(replies=["Sure, one moment."]))
    headers = _login(client, "C-101")

    answer = client.post(
        "/api/chat", json={"chat_id": "c1", "message": "I want to talk to a person"}, headers=headers
    )

    assert answer.status_code == 200
    body = answer.json()
    assert body["ticket"]["ticket_id"] == "T-0001"
    assert body["reply"].endswith(
        "Ticket T-0001 (open). Our team replies within 24 hours."
    )


# --- T12: the new log events --------------------------------------------------
def test_T12a_the_five_new_log_events_are_written(tmp_path: Path) -> None:
    """T12-a: escalated, ticket_created, ticket_updated, refund_paid and refund_ticket, Phase 1 line shape."""
    from copilot.tickets import approve_refund_ticket, create_triaged_ticket

    log_path = tmp_path / "desk.jsonl"
    desk = _desk(log_path=log_path)
    store = _store(str(tmp_path / "tickets.db"))

    handover = create_triaged_ticket(desk, FakeChatModel(), "shock and smoke", "C-101", "safety")
    refund_ticket = desk.create(
        customer_id="C-103", reason="refund_review", summary="kettle refund",
        category="refund", order_id=KETTLE_ORDER,
        refund={"sku": KETTLE_SKU, "amount": KETTLE_AMOUNT, "refund_reason": "not_working"},
    )
    desk.set_status(refund_ticket["ticket_id"], "in_progress")
    approve_refund_ticket(desk, store, refund_ticket["ticket_id"])

    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines, "nothing was logged"
    for line in lines:
        assert {"time", "level", "event"} <= set(line)

    def _has(event: str, **keys: Any) -> bool:
        return any(
            line["event"] == event and all(line.get(k) == v for k, v in keys.items())
            for line in lines
        )

    assert _has("escalated", reason="safety", ticket_id=handover["ticket_id"])
    assert _has("ticket_created", ticket_id=handover["ticket_id"], reason="safety", priority="urgent")
    assert _has("ticket_updated", ticket_id=refund_ticket["ticket_id"], status="in_progress")
    assert _has("ticket_updated", ticket_id=refund_ticket["ticket_id"], status="resolved")
    assert _has("refund_paid", refund_id="RF-0001", amount=KETTLE_AMOUNT)
    assert _has("refund_ticket", ticket_id=refund_ticket["ticket_id"], amount=KETTLE_AMOUNT)


# --- T13: customers cannot touch money or statuses ----------------------------
def test_T13a_no_route_lets_a_customer_approve_or_change(tmp_path: Path) -> None:
    """T13-a: the backend offers exactly the five customer endpoints and nothing that approves or changes."""
    client, _, _ = _app(tmp_path)

    api_routes = {
        (method, route.path)
        for route in client.app.routes
        for method in getattr(route, "methods", set())
        if getattr(route, "path", "").startswith("/api/")
    }

    assert api_routes == {
        ("GET", "/api/health"),
        ("POST", "/api/login"),
        ("POST", "/api/logout"),
        ("POST", "/api/chat"),
        ("GET", "/api/tickets"),
    }


# --- X3: refunds survive a restart -------------------------------------------
def test_X3a_a_paid_refund_survives_a_restart(tmp_path: Path) -> None:
    """X3-a: a paid refund is in the SQLite file and a fresh store on that file still lists it."""
    db = str(tmp_path / "tickets.db")

    store = _store(db)
    assert store.issue_refund(MILK_ORDER, MILK_SKU, "expired")["amount"] == MILK_AMOUNT

    restarted = _store(db)
    refunds = restarted.list_refunds()
    assert [r["refund_id"] for r in refunds] == ["RF-0001"]
    assert refunds[0]["amount"] == MILK_AMOUNT
