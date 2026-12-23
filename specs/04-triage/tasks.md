# Tasks: Ticket triage (bonus)

Branch: to be created from main after Feature 3 is merged (or now as preparation).
Order: tests first (red), then code.

- [ ] 1 (R19, R19-b): Write `TicketTriage` shape tests | Files: tests/test_triage.py | Done when: 2 tests run and fail (no copilot/triage.py yet)
- [ ] 2 (R19, R19-b): Build `TicketTriage` Pydantic model in copilot/triage.py | Files: copilot/triage.py | Done when: task 1 tests pass
- [ ] 3 (R20): Write order-ID normalisation tests (QB-1001, qb1001, none, missed-by-AI) | Files: tests/test_triage.py | Done when: 3 tests run and fail
- [ ] 4 (R20): Build order-ID normalisation in `apply_priority_rules` | Files: copilot/triage.py | Done when: task 3 tests pass
- [ ] 5 (R21): Write safety-word tests (urgent + needs_human, any capitals) | Files: tests/test_triage.py | Done when: 3 tests run and fail
- [ ] 6 (R21): Build safety-word rules (whole word, any capitals) | Files: copilot/triage.py | Done when: task 5 tests pass
- [ ] 7 (R22): Write legal/complaint-word tests (at least high + needs_human) | Files: tests/test_triage.py | Done when: 3 tests run and fail
- [ ] 8 (R22): Build legal/complaint-word rules | Files: copilot/triage.py | Done when: task 7 tests pass
- [ ] 9 (R23): Write summary-length tests (cut at 120, keep at 120) | Files: tests/test_triage.py | Done when: 2 tests run and fail
- [ ] 10 (R23): Build summary cut to 120 chars | Files: copilot/triage.py | Done when: task 9 tests pass
- [ ] 11 (R19-a): Write `triage_message` test (calls with_structured_output once, then rules) | Files: tests/test_triage.py | Done when: 1 test runs and fails
- [ ] 12 (R19-a): Build `triage_message(text, model)` | Files: copilot/triage.py | Done when: task 11 tests pass
- [ ] 13 (CLI `triage` cmd): Add `triage` command to copilot/cli.py | Files: copilot/cli.py | Done when: `python -m copilot.cli triage "..."` prints the triage by hand
- [ ] Last: full suite green, spec Done, push, hand user PR text | Files: — | Done when: pytest green
