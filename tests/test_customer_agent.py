"""Customer agent tests: rules A1 to A7 (TECH-REQUIREMENTS-PHASE-2 sections 4 and 5).

No Gemini, no network, no key: the model is the Phase 1 scripted fake, the help
index is in-memory Qdrant with fake embeddings, the store reads the real data
folder read-only, the desk is SQLite ":memory:". The imports from
copilot.customer_agent sit inside each test on purpose: until the code task the
module does not exist and every test must fail on its own instead of breaking
the collection of the whole suite.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.messages import ToolMessage

from tests.fakes import FakeChatModel, fake_embeddings, memory_qdrant, scripted_tool_call

ROOT = Path(__file__).resolve().parent.parent
HELP_FOLDER = str(ROOT / "data" / "help")
CUSTOMERS_FILE = str(ROOT / "data" / "customers.json")
DATA_DIR = str(ROOT / "data")

# The exact text of the "Delivery fee" chunk, so the fake embeddings score it
# near 1 (they only match identical text, TECH-REQUIREMENTS section 8).
DELIVERY_CHUNK = (
    "The delivery fee is Rs 150 per order. Delivery is free when the items in "
    "your order cost Rs 5,000 or more."
)


def _store() -> Any:
    from copilot.store import Store

    return Store(data_dir=DATA_DIR)


def _desk() -> Any:
    from copilot.tickets import TicketDesk

    return TicketDesk(":memory:")


def _customers() -> dict[str, Any]:
    from copilot.customer_agent import load_customers

    return load_customers(CUSTOMERS_FILE)


def _search(*, build: bool = False) -> Any:
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    embeddings = fake_embeddings()
    if build:
        build_index(client, embeddings, folder=HELP_FOLDER)
    return HelpSearch(client, embeddings)


def _echo_from_tool(tool_name: str, prefix: str = "") -> Any:
    """A scripted reply built from the tool's result, the way the guide suggests."""

    def _reply(messages: list[Any]) -> str:
        for message in reversed(messages):
            if isinstance(message, ToolMessage) and message.name == tool_name:
                return f"{prefix}{message.content}"
        return f"(no {tool_name} result reached the model)"

    return _reply


# --- A1 and A4: the login check and exactly eight tools --------------------
def test_A1a_check_login_accepts_the_right_digits() -> None:
    """A1-a: C-101 + the last 4 of 0300-1234567 works; wrong digits or ID do not."""
    from copilot.customer_agent import check_login, load_customers

    customers = load_customers(CUSTOMERS_FILE)

    assert customers["C-101"]["name"] == "Ayesha Siddiqui"
    assert check_login(customers, "C-101", "4567") is True
    assert check_login(customers, "C-101", "4568") is False
    assert check_login(customers, "C-999", "4567") is False
    assert check_login(customers, "", "") is False


def test_A4a_exactly_the_eight_tools() -> None:
    """A4-a: the constant and the built agent both carry exactly the 8 names of A4."""
    from copilot.customer_agent import CUSTOMER_TOOL_NAMES, build_customer_agent

    expected = [
        "search_help",
        "get_my_orders",
        "get_order",
        "find_products",
        "check_refund",
        "request_refund",
        "create_ticket",
        "check_my_tickets",
    ]

    assert list(CUSTOMER_TOOL_NAMES) == expected

    from copilot.customer_agent import CustomerContext

    model = FakeChatModel(replies=["hi"])
    agent = build_customer_agent(model, _store(), _desk(), _search(), _customers())
    agent.invoke(
        {"messages": [("human", "hi")]},
        config={"configurable": {"thread_id": "C-101:chat-1"}},
        context=CustomerContext(customer_id="C-101"),
    )

    assert [tool.name for tool in model.bound_tools] == expected


# --- A5: instructions and the source ---------------------------------------
def test_A5a_reply_names_the_source() -> None:
    """A5-a: search runs, its result reaches the model, the reply names the source."""
    from copilot.customer_agent import build_customer_agent, chat_once, customer_instructions

    instructions = customer_instructions()
    assert "From:" in instructions
    assert "search_help" in instructions

    def _name_source(messages: list[Any]) -> str:
        for message in reversed(messages):
            if isinstance(message, ToolMessage) and message.name == "search_help":
                data = json.loads(str(message.content))
                if data.get("found"):
                    return "From: " + str(data["results"][0]["source"])
        return "(no source reached the model)"

    model = FakeChatModel(
        replies=[
            scripted_tool_call("search_help", query=DELIVERY_CHUNK),
            _name_source,
        ]
    )
    agent = build_customer_agent(model, _store(), _desk(), _search(build=True), _customers())

    found = chat_once(agent, "C-101", "chat-1", "How much is the delivery fee?")

    assert found["reply"].startswith("From:")
    assert "Delivery times and fees" in found["reply"]
    assert found["sources"] == ["Delivery times and fees › Delivery fee"]
    assert found["ticket"] is None


def test_A5b_not_found_offers_a_ticket_and_never_guesses() -> None:
    """A5-b: Lahore is not in the help center: the model sees found=False, the reply offers a ticket, no page is invented."""
    from copilot.customer_agent import build_customer_agent, chat_once, customer_instructions

    instructions = customer_instructions().lower()
    assert "not found" in instructions
    assert "ticket" in instructions
    assert "never" in instructions  # never guess

    def _offer_ticket(messages: list[Any]) -> str:
        for message in reversed(messages):
            if isinstance(message, ToolMessage) and message.name == "search_help":
                data = json.loads(message.content)
                assert data["found"] is False, "the Lahore question must be not found"
                assert data["results"] == []
                return "Sorry, I could not find that in our help center. I can create a ticket for you."
        return "(the search never ran)"

    model = FakeChatModel(
        replies=[
            scripted_tool_call("search_help", query="Do you have a shop in Lahore?"),
            _offer_ticket,
        ]
    )
    agent = build_customer_agent(model, _store(), _desk(), _search(build=True), _customers())

    found = chat_once(agent, "C-101", "chat-1", "Do you have a shop in Lahore?")

    assert "could not find" in found["reply"].lower()
    assert "ticket" in found["reply"].lower()
    assert found["sources"] == []


def test_A9b_reply_blocks_become_plain_text() -> None:
    """A9-b: Gemini 3 sends content blocks with a signature; the reply is still plain text."""
    from langchain_core.messages import AIMessage

    from copilot.customer_agent import build_customer_agent, chat_once

    blocks = [
        {"type": "text", "text": "The delivery fee is Rs 150.", "extras": {"signature": "sig-abc"}},
    ]
    model = FakeChatModel(replies=[AIMessage(content=blocks)])
    agent = build_customer_agent(model, _store(), _desk(), _search(), _customers())

    found = chat_once(agent, "C-101", "chat-1", "How much is delivery?")

    assert found["reply"] == "The delivery fee is Rs 150."
    assert "signature" not in found["reply"]


# --- A6: memory split by customer and chat ----------------------------------
def test_A6a_same_chat_id_is_split_by_customer() -> None:
    """A6-a: C-102 with the same chat_id and C-101 with another chat see nothing; the own thread remembers."""
    from langgraph.checkpoint.memory import InMemorySaver

    from copilot.customer_agent import build_customer_agent, chat_once

    seen: list[str] = []

    def _who_am_i(messages: list[Any]) -> str:
        seen.append(" || ".join(str(m.content) for m in messages))
        return "You are a QuickBasket customer."

    model = FakeChatModel(replies=["I am Ayesha, remember that."])
    agent = build_customer_agent(
        model, _store(), _desk(), _search(), _customers(), checkpointer=InMemorySaver()
    )

    chat_once(agent, "C-101", "chat-1", "I am Ayesha, remember that.")
    assert len(seen) == 0

    model.replies.append(_who_am_i)
    chat_once(agent, "C-102", "chat-1", "Who am I?")  # same chat_id, other customer
    model.replies.append(_who_am_i)
    chat_once(agent, "C-101", "chat-2", "Who am I?")  # same customer, other chat
    model.replies.append(_who_am_i)
    chat_once(agent, "C-101", "chat-1", "Who am I?")  # the original thread

    assert len(seen) == 3
    other_customer, other_chat, own_thread = seen
    assert "I am Ayesha" not in other_customer
    assert "I am Ayesha" not in other_chat
    assert "I am Ayesha" in own_thread  # the memory works at all


# --- A7: a foreign order is an unknown order --------------------------------
def _get_order_answer(customer_id: str, order_id: str) -> str:
    """Run get_order through the agent as this customer and return the tool's text."""
    from copilot.customer_agent import CustomerContext, build_customer_agent

    model = FakeChatModel(
        replies=[scripted_tool_call("get_order", order_id=order_id), "Here is the answer."]
    )
    agent = build_customer_agent(model, _store(), _desk(), _search(), _customers())
    state = agent.invoke(
        {"messages": [("human", f"What is in {order_id}?")]},
        config={"configurable": {"thread_id": f"{customer_id}:chat-1"}},
        context=CustomerContext(customer_id=customer_id),
    )
    tool_results = [m for m in state["messages"] if isinstance(m, ToolMessage)]
    assert tool_results, "get_order never ran"
    return str(tool_results[-1].content)


def test_A7a_foreign_order_equals_unknown_order() -> None:
    """A7-a: for C-105, Sana's QB-1003 gives the same not-found answer as QB-9999 — only the typed ID differs."""
    foreign = _get_order_answer("C-105", "QB-1003")
    unknown = _get_order_answer("C-105", "QB-9999")

    assert foreign.replace("QB-1003", "{id}") == unknown.replace("QB-9999", "{id}")
    assert foreign == "No order found with ID QB-1003."
    # nothing about the real owner, its items or status leaks
    for secret in ("Sana", "Tariq", "Clifton", "delivered", "items"):
        assert secret not in foreign
