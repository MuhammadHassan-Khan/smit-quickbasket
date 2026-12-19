# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

## 1. Approach
Two new modules plus the terminal front. `logs.py` is built first and alone (pure Python: JSON Lines writer + summary counter), because the agent writes every event through it. Then `agent.py`: the 5 tools wrap the `Store` methods and return text, the system prompt is assembled from `data/policies.md` + the behavior rules, and `build_agent()` wires them into LangChain's `create_agent` with an in-memory checkpointer (one `thread_id` = one chat). Custom middleware logs messages and tool calls; LangChain's own middleware handles the rest in Feature 3. `cli.py` is the thin terminal layer: it streams **updates** (tool steps) while the agent runs and prints the final reply only after the run ends, because Feature 3's output check must see the whole reply first (R27).

**Middleware order (this feature):** logging middleware outermost for messages (before/after the run), tool-logging middleware around each tool call. Guardrails, PII, approval and limits arrive in Feature 3 and are documented in the Feature 3 plan.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event()` and `summarize_logs()` (L1-L8) |
| copilot/agent.py | new | `TOOL_NAMES`, the 5 tools, the system prompt (R25), `build_agent()` (R24, R26, R28) |
| copilot/cli.py | new | `chat`, `logs`, `logs --last N` commands (R27, L8) |
| tests/test_logs.py | new | the L1-L8 criteria |
| tests/test_agent.py | new | the R24-R26, R28, R29 criteria |
| specs/02-agent-logs/spec.md | changed | Status: Checked -> Done when merged |

## 3. Data
One log file per run, `logs/copilot.jsonl` (path can be given). One JSON object per line:
```json
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "tool_call",
 "thread_id": "3f2a...", "tool": "get_order", "args": {"order_id": "qb1001"},
 "ok": true, "ms": 12}
```
Chat state lives in LangGraph's in-memory checkpointer, keyed by `thread_id` (nothing on disk).
Store state (tickets, refunds) stays inside the `Store` instance given to `build_agent`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | file path, event name, level, any details | the dict written; creates the folder; masks every text value (also inside dicts/lists) and cuts to 500 chars | L1-L4 |
| `summarize_logs(path)` | file path | dict: `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`; missing file = all zeros | L7 |
| `TOOL_NAMES` | - | the exact list of 5 tool names | R24 |
| the 5 tools (`get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`) | the contract input names | the store result as text for the model; errors become readable text, never exceptions | R24, R28 |
| `system_prompt(policies_text, today)` (internal) | policies + date | the R25 + G5 instructions (G5's security block added in Feature 3) | R25 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | the model passed in, a store | the `create_agent` graph with 5 tools, prompt, logging middleware, in-memory saver if none given | R24-R26, R28, R29 |
| `chat` command | terminal input | streams tool steps, prints the reply at the end; `new`, `exit` | R27 |
| `logs` / `logs --last N` | terminal | summary, or the last N lines in readable form | L8 |

Rules used in code:
| Rule | How |
|---|---|
| R26 | one `thread_id` per chat (uuid), passed to every `invoke`; `new` mints a fresh one |
| R27 | `stream_mode="updates"`: print "using <tool>" as updates arrive; final text printed after the run |
| R28 | tool functions catch their own exceptions and return a message; plus `ToolErrorMiddleware`-style handling so a raised error still ends politely |
| R29 | `cli.chat` calls `get_model()` from `config.py` — the only place a model is made |

## 5. Screens
Terminal only:
```
$ python -m copilot.cli chat
Copilot ready. Type new for a new chat, exit to stop.
You> where is my order qb1005?
  ... using get_order
Copilot> Your order QB-1005 is out for delivery...
```
`logs` prints the summary counts; `logs --last 20` prints 20 readable lines.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R24a_exactly_five_tools | R24-a | tests/test_agent.py |
| test_R24b_fake_model_calls_get_order | R24-b | tests/test_agent.py |
| test_R24c_fake_model_creates_a_ticket | R24-c | tests/test_agent.py |
| test_R24d_tool_input_names_match_the_contract | R24-d | tests/test_agent.py |
| test_R25a_policies_are_in_the_system_prompt | R25-a | tests/test_agent.py |
| test_R25b_today_is_in_the_system_prompt | R25-b | tests/test_agent.py |
| test_R25c_behaviour_rules_are_in_the_system_prompt | R25-c | tests/test_agent.py |
| test_R25d_two_agents_use_their_own_store | R25-d | tests/test_agent.py |
| test_R26a_same_thread_remembers_the_first_message | R26-a | tests/test_agent.py |
| test_R26b_other_thread_does_not_see_it | R26-b | tests/test_agent.py |
| test_R26c_new_chat_shares_nothing | R26-c | tests/test_agent.py |
| test_R27a_reply_printed_only_at_the_end | R27-a | tests/test_agent.py |
| test_R27b_new_starts_a_new_thread | R27-b | tests/test_agent.py |
| test_R27c_exit_ends_cleanly | R27-c | tests/test_agent.py |
| test_R28a_broken_tool_does_not_crash | R28-a | tests/test_agent.py |
| test_R28b_broken_tool_is_logged_as_error | R28-b | tests/test_logs.py |
| test_R29a_only_config_creates_a_model | R29-a | tests/test_agent.py |
| test_R29b_the_model_passed_in_is_used | R29-b | tests/test_agent.py |
| test_L1a_one_json_object_per_line | L1-a | tests/test_logs.py |
| test_L1b_missing_folder_is_created | L1-b | tests/test_logs.py |
| test_L2a_every_line_has_time_level_event_thread | L2-a | tests/test_logs.py |
| test_L3a_event_names_and_levels | L3-a | tests/test_logs.py |
| test_L4a_personal_data_is_masked | L4-a | tests/test_logs.py |
| test_L4b_long_message_is_cut_to_500 | L4-b | tests/test_logs.py |
| test_L4b2_exactly_500_is_kept | L4-b2 | tests/test_logs.py |
| test_L4c_api_key_never_logged | L4-c | tests/test_logs.py |
| test_L5a_tool_call_line_has_args_ok_ms | L5-a | tests/test_logs.py |
| test_L6a_approval_line_has_tool_decision_reason | L6-a | tests/test_logs.py |
| test_L7a_summary_counts_are_exact | L7-a | tests/test_logs.py |
| test_L7b_missing_file_gives_all_zeros | L7-b | tests/test_logs.py |
| test_L7c_summary_has_exactly_those_keys | L7-c | tests/test_logs.py |
| test_L8a_logs_command_prints_the_summary | L8-a | tests/test_agent.py |
| test_L8b_logs_last_n_prints_n_lines | L8-b | tests/test_agent.py |

## 7. Risks
- **A tool error ends the run by default** (LangChain behaviour): tools catch their own exceptions and return readable text; a middleware safety net turns any escaped error into the R28 apology instead of a crash. Tested with a deliberately broken tool.
- **Streaming the reply word by word** would show text before Feature 3's output check: we stream *updates* (steps) only, and print the final message after the run. Tested by asserting the reply is not in the streamed chunks.
- **`thread_id` mix-ups**: every test that checks memory passes explicit config with a thread; the `new` command mints a fresh uuid.
- **Log masking applied only at the top level**: `log_event` masks text inside nested dicts and lists too (an `args` dict holds customer text).
- **Counting rule for `blocked`**: `guardrail_blocked` + `prompt_leak_blocked` (both kinds, L7); for `refunds_approved`: `approval` lines with decision `approve` **or** `auto`.
- **The fake model must drive a real agent loop**: `tests/fakes.py` already proves this (setup test); new tests script tool calls and assert the history.
