# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (L1, L2, L3): Write the log-writing tests | Files: tests/test_logs.py | Done when: 4 tests run and fail (no copilot/logs.py yet)
- [x] 2 (L1, L2, L3): Build `log_event()` | Files: copilot/logs.py | Done when: task 1 tests pass
- [x] 3 (L4): Write the masking and 500-char tests | Files: tests/test_logs.py | Done when: 4 tests run and fail
- [x] 4 (L4): Mask and cut inside `log_event()` | Files: copilot/logs.py | Done when: task 3 tests pass, including nested dicts and "key never logged"
- [x] 5 (L7): Write the summary tests | Files: tests/test_logs.py | Done when: 3 tests run and fail
- [x] 6 (L7): Build `summarize_logs()` | Files: copilot/logs.py | Done when: task 5 tests pass
- [ ] 7 (R24, R28): Write the tool tests (5 tools, input names, fake model drives a call, broken tool) | Files: tests/test_agent.py | Done when: 5 tests run and fail (no copilot/agent.py yet)
- [ ] 8 (R24, R28): Build the 5 tools | Files: copilot/agent.py | Done when: task 7 tests pass
- [ ] 9 (R25): Write the system-prompt tests | Files: tests/test_agent.py | Done when: 4 tests run and fail
- [ ] 10 (R25): Build the system prompt (policies, today, behaviour rules) | Files: copilot/agent.py | Done when: task 9 tests pass
- [ ] 11 (R24, R26, R29): Write the agent, memory and model tests | Files: tests/test_agent.py | Done when: 6 tests run and fail
- [ ] 12 (R24, R26, R29): Build `build_agent()` with checkpointer and logging middleware | Files: copilot/agent.py | Done when: task 11 tests pass
- [ ] 13 (R27, L8): Write the CLI tests (steps shown, reply at end, new, exit, logs, logs --last) | Files: tests/test_agent.py | Done when: 4 tests run and fail (no copilot/cli.py yet)
- [ ] 14 (R27, L8): Build the `chat`, `logs` and `logs --last N` commands | Files: copilot/cli.py | Done when: task 13 tests pass
- [ ] 15 (L5, L6): Write and build the tool-call and approval log lines | Files: tests/test_logs.py, copilot/agent.py | Done when: both lines have every field from section 6
- [ ] 16 (R28): The broken-tool-by-hand check: a failing tool, the apology, the `error` line | Files: (none) | Done when: chat continues and the log shows the error
- [ ] 17: Try the 5-message chat from the plan by hand, then `logs` and `logs --last 20` | Files: (none) | Done when: every expected result matches and no personal data is in the log
- [ ] Last: run `python -m pytest`, set the spec status to Done | Done when: all tests are green
