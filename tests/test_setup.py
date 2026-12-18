"""Setup tests (TECH-REQUIREMENTS S7). They never call the real model and never need .env."""

from __future__ import annotations

import json
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.tools import tool

from copilot.config import store_today
from tests.fakes import FakeChatModel, scripted_tool_call

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"


def test_S7a_data_files_load_25_orders_and_20_products() -> None:
    """The given data files load: 25 orders, 20 products."""
    orders = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((DATA_DIR / "products.json").read_text(encoding="utf-8"))

    assert len(orders) == 25
    assert len(products) == 20
    assert orders[0]["order_id"] == "QB-1001"
    assert products[0]["sku"] == "F-101"
    assert (DATA_DIR / "policies.md").read_text(encoding="utf-8").startswith("# QuickBasket")


def test_S7b_fake_model_works_inside_an_agent_that_calls_one_tool() -> None:
    """The fake model runs inside create_agent and one real tool call happens."""

    @tool
    def echo_order_id(order_id: str) -> str:
        """Return the order ID you were given."""
        return order_id.upper()

    fake = FakeChatModel(replies=[scripted_tool_call("echo_order_id", order_id="qb1001"), "Found it."])
    agent = create_agent(fake, tools=[echo_order_id], system_prompt="You are a test agent.")

    result = agent.invoke({"messages": [("human", "Look up qb1001")]})

    messages = result["messages"]
    tool_messages = [m for m in messages if m.type == "tool"]
    assert len(tool_messages) == 1
    assert tool_messages[0].content == "QB1001"
    assert messages[-1].content == "Found it."
    assert fake.call_count == 2


def test_S7c_settings_are_read_from_the_environment(monkeypatch) -> None:
    """STORE_TODAY and the other settings come from the environment, not from code.

    load_dotenv is switched off here so the test reads only the process
    environment: tests must never depend on a real .env file.
    """
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda: None)

    monkeypatch.setenv("STORE_TODAY", "2026-01-02")
    assert store_today() == "2026-01-02"

    monkeypatch.setenv("STORE_TODAY", "  2026-12-21  ")
    assert store_today() == "2026-12-21"

    monkeypatch.delenv("STORE_TODAY", raising=False)
    assert store_today() == ""


def test_S7d_settings_default_is_the_project_date() -> None:
    """With the .env.example value, today is 21 December 2026."""
    from dotenv import dotenv_values

    example = dotenv_values(ROOT / ".env.example")
    assert example["STORE_TODAY"] == "2026-12-21"
    assert example["MODEL"].startswith("google_genai:")
