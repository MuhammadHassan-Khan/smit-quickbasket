"""Feature 2 tests: the log file and its summary (L1 to L8, R28-b).

Every test writes into pytest's tmp_path. Nothing here calls the real model
and nothing needs .env.
"""

from __future__ import annotations

import json
from pathlib import Path

from copilot.logs import log_event
from copilot.store import Store
from tests.fakes import FakeChatModel, scripted_tool_call

TODAY = "2026-12-21"


def summarize(path: Path) -> dict[str, int]:
    """Run summarize_logs (imported lazily: the function arrives with task 6)."""
    from copilot.logs import summarize_logs

    return summarize_logs(path)


def read_lines(path: Path) -> list[dict]:
    """Every line of the log file, parsed back into dicts."""
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


# --- L1: one JSON object per line ------------------------------------------
def test_L1a_one_json_object_per_line(tmp_path: Path) -> None:
    """Three events, three lines, every line parses as JSON (L1)."""
    path = tmp_path / "copilot.jsonl"
    for i in range(3):
        log_event(path, "message_in", text=f"hello {i}")

    raw = path.read_text(encoding="utf-8").splitlines()
    assert len(raw) == 3
    for line in raw:
        assert isinstance(json.loads(line), dict)


def test_L1b_missing_folder_is_created(tmp_path: Path) -> None:
    """The folder is made if it does not exist yet (L1)."""
    path = tmp_path / "no" / "such" / "folder" / "copilot.jsonl"
    assert not path.exists()

    log_event(path, "message_in", text="hi")

    assert path.exists()
    assert read_lines(path)[0]["event"] == "message_in"


# --- L2: time, level, event, thread_id -------------------------------------
def test_L2a_every_line_has_time_level_event_thread(tmp_path: Path) -> None:
    """Every line carries an ISO time, a level, an event and the chat ID (L2)."""
    from datetime import datetime

    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="hi", thread_id="thread-1")
    log_event(path, "message_out", text="hello", thread_id="thread-1")

    lines = read_lines(path)
    assert len(lines) == 2
    for obj in lines:
        datetime.fromisoformat(obj["time"])  # must parse
        assert obj["level"] in {"INFO", "WARNING", "ERROR"}
        assert obj["event"] in {"message_in", "message_out"}
        assert obj["thread_id"] == "thread-1"


# --- L3: event names and levels --------------------------------------------
def test_L3a_event_names_and_levels(tmp_path: Path) -> None:
    """Each event is logged with its level from section 6 (L3)."""
    path = tmp_path / "copilot.jsonl"
    expected = {
        "message_in": "INFO",
        "message_out": "INFO",
        "tool_call": "INFO",
        "approval": "INFO",
        "guardrail_blocked": "WARNING",
        "prompt_leak_blocked": "WARNING",
        "chat_flagged": "WARNING",
        "error": "ERROR",
    }

    log_event(path, "message_in", text="hi")
    log_event(path, "message_out", text="hello")
    log_event(path, "tool_call", tool="get_order", args={}, ok=True, ms=3)
    log_event(path, "approval", tool="issue_refund", decision="approve", reason="ok")
    log_event(path, "guardrail_blocked", rule="jailbreak", text="ignore previous")
    log_event(path, "prompt_leak_blocked")
    log_event(path, "chat_flagged", ticket_id="T-0001")
    log_event(path, "error", where="tool:get_order", error="boom")

    lines = read_lines(path)
    assert [line["event"] for line in lines] == list(expected)
    for line in lines:
        assert line["level"] == expected[line["event"]]

    # section 6: message_in also carries the text and its length
    assert isinstance(lines[0]["text"], str)
    assert isinstance(lines[0]["chars"], int)


# --- L4: masking, 500 characters, no API key -------------------------------
def test_L4a_personal_data_is_masked(tmp_path: Path) -> None:
    """Phone, CNIC, email and card are labels in the line, never the real values (L4)."""
    path = tmp_path / "copilot.jsonl"
    secrets = ["0300-1234567", "35202-1234567-1", "ahmed@example.com", "4111 1111 1111 1111"]
    text = f"Call {secrets[0]} cnic {secrets[1]} mail {secrets[2]} card {secrets[3]}"

    log_event(path, "message_in", text=text, thread_id="t1")

    raw = path.read_text(encoding="utf-8")
    for label in ("[PHONE]", "[CNIC]", "[EMAIL]", "[CARD]"):
        assert label in raw
    for secret in secrets:
        assert secret not in raw


def test_L4b_long_message_is_cut_to_500(tmp_path: Path) -> None:
    """A message over 500 characters is stored cut to 500; blocked text to 200 (L4)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="x" * 501, thread_id="t1")
    log_event(path, "guardrail_blocked", rule="too_long", text="y" * 300)

    lines = read_lines(path)
    assert len(lines[0]["text"]) == 500
    assert len(lines[1]["text"]) == 200


def test_L4b2_exactly_500_is_kept(tmp_path: Path) -> None:
    """Exactly 500 characters stay exactly as they are (L4)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="a" * 500, thread_id="t1")

    assert len(read_lines(path)[0]["text"]) == 500


def test_L4c_api_key_never_logged(tmp_path: Path) -> None:
    """The API key never reaches the file, whatever field or text it hides in (L4)."""
    path = tmp_path / "copilot.jsonl"
    key = "AIzaSyFakeKeyForTests1234567890abcd"

    log_event(path, "message_in", text=f"my key is {key}", api_key=key, thread_id="t1")
    log_event(path, "error", where="model", error=f"bad key {key}")

    raw = path.read_text(encoding="utf-8")
    assert key not in raw
    assert len(read_lines(path)) == 2  # the lines themselves still exist


# --- L5: tool call lines ----------------------------------------------------
def test_L5a_tool_call_line_has_args_ok_ms(tmp_path: Path) -> None:
    """A tool call line shows the tool, its masked inputs, the result and the time (L5)."""
    path = tmp_path / "copilot.jsonl"
    log_event(
        path,
        "tool_call",
        tool="get_order",
        args={"order_id": "qb1001", "phone": "0300-1234567"},
        ok=True,
        ms=12,
        thread_id="t1",
    )

    line = read_lines(path)[0]
    assert line["tool"] == "get_order"
    assert line["args"]["order_id"] == "qb1001"
    assert line["args"]["phone"] == "[PHONE]"  # masked inside dicts too
    assert line["ok"] is True
    assert isinstance(line["ms"], int)


# --- L6: staff decisions ----------------------------------------------------
def test_L6a_approval_line_has_tool_decision_reason(tmp_path: Path) -> None:
    """An approval line carries the tool, the decision and the reason (L6)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "approval", tool="issue_refund", decision="approve", reason="staff approved", thread_id="t1")
    log_event(path, "approval", tool="issue_refund", decision="reject", reason="not sure", thread_id="t1")
    log_event(path, "approval", tool="issue_refund", decision="auto", reason="under the limit", thread_id="t1")

    lines = read_lines(path)
    assert [line["event"] for line in lines] == ["approval", "approval", "approval"]
    assert [line["decision"] for line in lines] == ["approve", "reject", "auto"]
    for line in lines:
        assert line["tool"] == "issue_refund"
        assert isinstance(line["reason"], str) and line["reason"]


# --- L7: the summary --------------------------------------------------------
def test_L7a_summary_counts_are_exact(tmp_path: Path) -> None:
    """The summary counts every kind of line exactly (L7)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="a")
    log_event(path, "message_in", text="b")
    log_event(path, "message_out", text="answer")
    log_event(path, "tool_call", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "tool_call", tool="check_refund", args={}, ok=True, ms=2)
    log_event(path, "tool_call", tool="get_order", args={}, ok=False, ms=3)
    log_event(path, "guardrail_blocked", rule="jailbreak", text="bad")
    log_event(path, "approval", tool="issue_refund", decision="approve", reason="ok")
    log_event(path, "approval", tool="issue_refund", decision="reject", reason="no")
    log_event(path, "error", where="model", error="boom")

    assert summarize(path) == {
        "messages_in": 2,
        "messages_out": 1,
        "tool_calls": 3,
        "tool_errors": 1,
        "blocked": 1,
        "refunds_approved": 1,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7b_missing_file_gives_all_zeros(tmp_path: Path) -> None:
    """A missing log file summarizes to all zeros, never an error (L7)."""
    summary = summarize(tmp_path / "does" / "not" / "exist.jsonl")
    assert summary == {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }


def test_L7c_summary_has_exactly_those_keys(tmp_path: Path) -> None:
    """The summary dict has exactly the eight keys from the contract (L7)."""
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", text="a")

    assert set(summarize(path)) == {
        "messages_in",
        "messages_out",
        "tool_calls",
        "tool_errors",
        "blocked",
        "refunds_approved",
        "refunds_rejected",
        "errors",
    }


# --- R28-b: a broken tool is an error line ---------------------------------
class _BrokenStore(Store):
    """A store whose order lookup explodes (R28)."""

    def get_order(self, order_id: str):  # type: ignore[override]
        raise RuntimeError("lookup exploded")


def test_R28b_broken_tool_is_logged_as_error(tmp_path: Path) -> None:
    """A tool that raises leaves an `error` line behind and the run still ends (R28)."""
    from copilot.agent import build_agent  # lazy: agent.py arrives with task 8

    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            scripted_tool_call("get_order", order_id="QB-1001"),
            "I am sorry, that went wrong. I can create a ticket for you.",
        ]
    )
    agent = build_agent(model, _BrokenStore(data_dir="data", today=TODAY), log_path=path)

    agent.invoke(
        {"messages": [("human", "where is my order QB-1001")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )

    lines = read_lines(path)
    events = [line["event"] for line in lines]
    assert "error" in events
    error_line = next(line for line in lines if line["event"] == "error")
    assert error_line["level"] == "ERROR"
    assert error_line["where"] == "tool:get_order"
    # L5: the failed call itself is logged with its inputs and ok false
    tool_line = next(line for line in lines if line["event"] == "tool_call")
    assert tool_line["tool"] == "get_order"
    assert tool_line["ok"] is False
    assert isinstance(tool_line["ms"], int)
    assert tool_line["thread_id"] == "chat-1"
