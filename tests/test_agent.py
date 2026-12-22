"""Feature 2 tests: the agent, its memory and the terminal (R24 to R29, L8).

Every test uses the fake model from tests/fakes.py and pytest's tmp_path for
the log file. Nothing here calls the real model and nothing needs .env.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from copilot.config import store_today
from copilot.logs import log_event
from copilot.store import Store
from tests.fakes import FakeChatModel, scripted_tool_call

ROOT = Path(__file__).resolve().parent.parent
TODAY = "2026-12-21"


@pytest.fixture()
def store() -> Store:
    return Store(data_dir="data", today=TODAY)


def read_lines(path: Path) -> list[dict]:
    """Every line of a log file, parsed back into dicts."""
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _build(*args, **kwargs):
    """Build an agent through copilot.agent.

    Imported lazily on purpose: the tests are written before the module
    exists (tasks 7 to 12), so every task can watch its own tests go green.
    """
    from copilot.agent import build_agent

    return build_agent(*args, **kwargs)


def _cli():
    """Import copilot.cli the same way (the module arrives with task 14)."""
    from copilot import cli

    return cli


def cfg(thread_id: str = "chat-test") -> dict:
    """The config every invoke needs: the agent has an in-memory checkpointer (R26)."""
    return {"configurable": {"thread_id": thread_id}}


def run_chat(user_lines: list[str], replies: list, tmp_path: Path) -> tuple[list[str], FakeChatModel]:
    """Run the chat command with scripted input; return (everything printed, the fake model)."""
    fake = FakeChatModel(replies=replies)
    out: list[str] = []
    script = iter(user_lines)
    _cli().chat(
        input_fn=lambda _prompt: next(script),
        write=out.append,
        model=fake,
        store=Store(data_dir="data", today=TODAY),
        log_path=tmp_path / "copilot.jsonl",
    )
    return out, fake


# --- R24: the five tools ----------------------------------------------------
def test_R24a_exactly_five_tools(store: Store, tmp_path: Path) -> None:
    """The agent has exactly the five tools from the contract, no more, no fewer (R24)."""
    from copilot.agent import TOOL_NAMES

    fake = FakeChatModel(replies=["hello"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    agent.invoke({"messages": [("human", "hi")]}, config=cfg())

    assert TOOL_NAMES == ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]
    assert [tool.name for tool in fake.bound_tools] == TOOL_NAMES


def test_R24b_fake_model_calls_get_order(store: Store, tmp_path: Path) -> None:
    """A scripted get_order call really runs and the order lands in the history (R24)."""
    fake = FakeChatModel(
        replies=[scripted_tool_call("get_order", order_id="qb1001"), "Your order is delivered."]
    )
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")

    result = agent.invoke({"messages": [("human", "where is qb1001")]}, config=cfg())

    tool_messages = [m for m in result["messages"] if m.type == "tool"]
    assert len(tool_messages) == 1
    assert "QB-1001" in str(tool_messages[0].content)
    assert fake.call_count == 2
    assert result["messages"][-1].content == "Your order is delivered."


def test_R24c_fake_model_creates_a_ticket(store: Store, tmp_path: Path) -> None:
    """A scripted create_ticket call makes a real ticket with the next T- number (R24)."""
    fake = FakeChatModel(
        replies=[
            scripted_tool_call(
                "create_ticket",
                summary="Customer cannot log in",
                category="other",
                priority="normal",
            ),
            "I created the ticket.",
        ]
    )
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")

    agent.invoke({"messages": [("human", "the app is broken for me")]}, config=cfg())

    tickets = store.list_tickets()
    assert len(tickets) == 1
    assert tickets[0]["ticket_id"] == "T-0001"
    assert tickets[0]["summary"] == "Customer cannot log in"


def test_R24d_tool_input_names_match_the_contract(store: Store, tmp_path: Path) -> None:
    """Every tool input has exactly the name from the contract (R24)."""
    fake = FakeChatModel(replies=["hello"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    agent.invoke({"messages": [("human", "hi")]}, config=cfg())

    tools = {tool.name: tool for tool in fake.bound_tools}
    assert set(tools["get_order"].args) == {"order_id"}
    assert set(tools["find_products"].args) == {"query"}
    assert set(tools["check_refund"].args) == {"order_id", "sku", "reason"}
    assert set(tools["issue_refund"].args) == {"order_id", "sku", "reason"}
    assert set(tools["create_ticket"].args) == {"summary", "category", "priority", "order_id"}


# --- R25: the instructions --------------------------------------------------
def test_R25a_policies_are_in_the_system_prompt(store: Store, tmp_path: Path) -> None:
    """The system prompt contains the text of data/policies.md (R25)."""
    fake = FakeChatModel(replies=["hello"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    agent.invoke({"messages": [("human", "hi")]}, config=cfg())

    first = fake.received[0][0]
    assert first.type == "system"
    policies = (ROOT / "data" / "policies.md").read_text(encoding="utf-8")
    assert policies.strip() in str(first.content)


def test_R25b_today_is_in_the_system_prompt(store: Store, tmp_path: Path) -> None:
    """The system prompt says what today is, so the copilot can count days (R25)."""
    fake = FakeChatModel(replies=["hello"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    agent.invoke({"messages": [("human", "hi")]}, config=cfg())

    system = str(fake.received[0][0].content)
    assert TODAY in system
    assert TODAY == store_today() or TODAY == store.today  # the store's date, from settings


def test_R25c_behaviour_rules_are_in_the_system_prompt(store: Store, tmp_path: Path) -> None:
    """The five behaviour rules from R25 are written in the instructions (R25)."""
    fake = FakeChatModel(replies=["hello"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    agent.invoke({"messages": [("human", "hi")]}, config=cfg())

    system = str(fake.received[0][0].content).lower()
    assert "use the tools" in system and "never invent" in system
    assert "check the refund before promising" in system
    assert "reply in the customer" in system
    assert "talk only about quickbasket" in system
    assert "create a ticket when" in system


def test_R25d_two_agents_use_their_own_store(tmp_path: Path) -> None:
    """Two agents built with two stores never touch each other's data (R25)."""
    store_a, store_b = Store(data_dir="data", today=TODAY), Store(data_dir="data", today=TODAY)
    fake_a = FakeChatModel(
        replies=[
            scripted_tool_call(
                "create_ticket", summary="From agent A", category="other", priority="normal"
            ),
            "Done.",
        ]
    )
    fake_b = FakeChatModel(replies=["hello from B"])
    agent_a = _build(fake_a, store_a, log_path=tmp_path / "a.jsonl")
    agent_b = _build(fake_b, store_b, log_path=tmp_path / "b.jsonl")

    agent_a.invoke({"messages": [("human", "make a ticket")]}, config=cfg("agent-a"))
    agent_b.invoke({"messages": [("human", "hello")]}, config=cfg("agent-b"))

    assert len(store_a.list_tickets()) == 1
    assert store_b.list_tickets() == []


# --- R26: memory inside one chat -------------------------------------------
def test_R26a_same_thread_remembers_the_first_message(store: Store, tmp_path: Path) -> None:
    """The second call in one thread still sees the first message (R26)."""
    fake = FakeChatModel(replies=["first answer", "second answer"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")
    config = {"configurable": {"thread_id": "chat-1"}}

    result_one = agent.invoke({"messages": [("human", "my order is QB-1001")]}, config=config)
    result_two = agent.invoke({"messages": [("human", "and its status?")]}, config=config)

    assert fake.call_count == 2
    second_call = fake.last_messages
    assert any("my order is QB-1001" in str(m.content) for m in second_call)
    assert result_one["messages"][-1].content == "first answer"
    assert result_two["messages"][-1].content == "second answer"


def test_R26b_other_thread_does_not_see_it(store: Store, tmp_path: Path) -> None:
    """A different thread starts with an empty memory (R26)."""
    fake = FakeChatModel(replies=["first answer", "second answer"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")

    agent.invoke({"messages": [("human", "secret first chat")]}, config={"configurable": {"thread_id": "chat-1"}})
    agent.invoke({"messages": [("human", "hello in the second chat")]}, config={"configurable": {"thread_id": "chat-2"}})

    second_call = fake.last_messages
    assert not any("secret first chat" in str(m.content) for m in second_call)
    assert any("hello in the second chat" in str(m.content) for m in second_call)


def test_R26c_new_chat_shares_nothing(tmp_path: Path) -> None:
    """After `new` the copilot remembers nothing from the chat before it (R26)."""
    out, fake = run_chat(
        ["my name is Ahmed and my order is QB-1001", "new", "hello again", "exit"],
        ["first answer", "second answer"],
        tmp_path,
    )

    assert fake.call_count == 2
    # the first chat did see its own message (positive control)
    assert any("my name is Ahmed" in str(m.content) for m in fake.received[0])
    # the new chat does not
    assert not any("my name is Ahmed" in str(m.content) for m in fake.received[-1])
    assert any("new chat" in line.lower() for line in out)


# --- R27: the terminal chat -------------------------------------------------
def test_R27a_reply_printed_only_at_the_end(tmp_path: Path) -> None:
    """Tool steps appear while it works; the reply is printed once, at the end (R27)."""
    out, _fake = run_chat(
        ["where is my order qb1001", "exit"],
        [scripted_tool_call("get_order", order_id="qb1001"), "Your order QB-1001 is delivered."],
        tmp_path,
    )

    step_at = next(i for i, line in enumerate(out) if "get_order" in line)
    reply_at = next(i for i, line in enumerate(out) if "delivered" in line)
    assert step_at < reply_at
    assert sum("delivered" in line for line in out) == 1  # once, not word by word
    assert not any("delivered" in line for line in out[:step_at])


def test_R27b_new_starts_a_new_thread(tmp_path: Path) -> None:
    """`new` starts a fresh chat: a new thread ID in the log, a fresh memory (R27)."""
    log = tmp_path / "copilot.jsonl"
    fake = FakeChatModel(replies=["first answer", "second answer"])
    out: list[str] = []
    script = iter(["first message", "new", "second message", "exit"])
    _cli().chat(
        input_fn=lambda _prompt: next(script),
        write=out.append,
        model=fake,
        store=Store(data_dir="data", today=TODAY),
        log_path=log,
    )

    assert any("new chat" in line.lower() for line in out)
    threads = [line["thread_id"] for line in read_lines(log) if line["event"] == "message_in"]
    assert len(threads) == 2
    assert threads[0] != threads[1]


def test_R27c_exit_ends_cleanly(tmp_path: Path) -> None:
    """`exit` ends the program cleanly, without asking the model anything (R27)."""
    out, fake = run_chat(["exit"], [], tmp_path)

    assert any("goodbye" in line.lower() for line in out)
    assert fake.call_count == 0  # the model was never called


# --- R28: a broken tool never kills the chat --------------------------------
class _BrokenStore(Store):
    """A store whose order lookup explodes (R28)."""

    def get_order(self, order_id: str):  # type: ignore[override]
        raise RuntimeError("lookup exploded")


def test_R28a_broken_tool_does_not_crash(tmp_path: Path) -> None:
    """The run does not crash: the reply apologises and offers a ticket (R28)."""
    fake = FakeChatModel(
        replies=[
            scripted_tool_call("get_order", order_id="QB-1001"),
            "I am sorry, something went wrong. I can create a ticket for you.",
        ]
    )
    agent = _build(fake, _BrokenStore(data_dir="data", today=TODAY), log_path=tmp_path / "copilot.jsonl")

    result = agent.invoke({"messages": [("human", "where is my order QB-1001")]}, config=cfg())

    reply = str(result["messages"][-1].content).lower()
    assert "sorry" in reply
    assert "ticket" in reply


# --- R29: the model comes from the settings ---------------------------------
def test_R29a_only_config_creates_a_model() -> None:
    """No file except config.py builds a model or reads a key (R29)."""
    banned = (
        "ChatGoogleGenerativeAI",
        "GoogleGenerativeAI",
        "init_chat_model",
        "ChatOpenAI",
        "load_dotenv",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
    )
    for path in sorted((ROOT / "copilot").glob("*.py")):
        if path.name == "config.py":
            continue
        text = path.read_text(encoding="utf-8")
        for name in banned:
            assert name not in text, f"{path.name} must never contain {name}"


def test_R29b_the_model_passed_in_is_used(store: Store, tmp_path: Path) -> None:
    """The agent talks to exactly the model it was given (R29)."""
    fake = FakeChatModel(replies=["hi there"])
    agent = _build(fake, store, log_path=tmp_path / "copilot.jsonl")

    result = agent.invoke({"messages": [("human", "hello")]}, config=cfg())

    assert fake.call_count == 1
    assert any("hello" in str(m.content) for m in fake.last_messages)
    assert result["messages"][-1].content == "hi there"


# --- L8: the logs command ---------------------------------------------------
def test_L8a_logs_command_prints_the_summary(tmp_path: Path) -> None:
    """`logs` prints the summary counts in a readable form (L8)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="a")
    log_event(path, "message_in", text="b")
    log_event(path, "message_out", text="answer")

    out: list[str] = []
    code = _cli().main(["logs"], write=out.append, log_path=path)

    assert code == 0
    assert any("messages_in" in line and "2" in line for line in out)
    assert any("messages_out" in line and "1" in line for line in out)


def test_L8b_logs_last_n_prints_n_lines(tmp_path: Path) -> None:
    """`logs --last 20` prints the last 20 lines, readable, not raw JSON (L8)."""
    path = tmp_path / "copilot.jsonl"
    for i in range(25):
        log_event(path, "message_in", text=f"message {i}", thread_id="t1")

    out: list[str] = []
    code = _cli().main(["logs", "--last", "20"], write=out.append, log_path=path)

    assert code == 0
    shown = [line for line in out if "message_in" in line]
    assert len(shown) == 20
    assert all(not line.strip().startswith("{") for line in shown)
    body = "\n".join(shown)
    assert "message 24" in body  # newest kept
    assert "message 4" not in body  # oldest dropped
