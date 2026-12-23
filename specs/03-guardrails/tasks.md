# Tasks: Guardrails and evals (Feature 3)

Branch: `feature/03-guardrails` — spec committed (`specs/03-guardrails/spec.md`, Status: Draft).
Order: tests first (red), then code, one task at a time, commit after each task.

- [ ] 1 (G1, G2): Write `check_input` tests | Files: tests/test_guardrails.py | Done when: 4 tests run and fail (no `check_input` yet)
- [ ] 2 (G1, G2): Build `check_input(text)` in copilot/safety.py | Files: copilot/safety.py | Done when: task 1 tests pass
- [ ] 3 (G3, G5): Write system-prompt security-rule tests (G5-a, G5-b) | Files: tests/test_guardrails.py | Done when: 2 tests run and fail
- [ ] 4 (G3, G5): Add G5 security rules + canary line to `system_prompt` | Files: copilot/agent.py | Done when: task 3 tests pass
- [ ] 5 (G1–G4, G6): Write guardrail-middleware tests (block → model never called, G3 reply exact, log line, strikes, G4 ticket) | Files: tests/test_guardrails.py | Done when: 6 tests run and fail
- [ ] 6 (G1–G4, G6): Build `GuardrailMiddleware` (before_agent input block, strikes, G4 ticket; after_model leak check + G6 strike) | Files: copilot/agent.py | Done when: task 5 tests pass
- [ ] 7 (G7): Write PII both-ways tests | Files: tests/test_guardrails.py | Done when: 2 tests run and fail
- [ ] 8 (G7): Add G7 PII masking (input via before_model, output via after_model) | Files: copilot/agent.py | Done when: task 7 tests pass
- [ ] 9 (G8): Write staff-approval tests (approve pays, reject does not, approval line logged) | Files: tests/test_guardrails.py | Done when: 4 tests run and fail
- [ ] 10 (G8): Wire `HumanInTheLoopMiddleware(interrupt_on={"issue_refund": True})` into `build_agent` | Files: copilot/agent.py | Done when: task 9 tests pass (pause before issue_refund)
- [ ] 11 (G8, L6): Build the approval prompt in `cli.chat` (show details, ask approve/reject, log decision, resume) | Files: copilot/cli.py | Done when: approve pays / reject explains politely by hand
- [ ] 12 (G9): Write limit tests (8 model calls → polite stop; 2 issue_refund per chat → stopped) | Files: tests/test_guardrails.py | Done when: 3 tests run and fail
- [ ] 13 (G9): Wire `ModelCallLimitMiddleware` + `ToolCallLimitMiddleware` into `build_agent` | Files: copilot/agent.py | Done when: task 12 tests pass
- [ ] 14: Full suite green + hand checks (3 attacks in one chat → ticket; refund approve + reject; no personal data in log) | Files: — | Done when: pytest green and hand checks match
- [ ] 15 (G11, G12): Write `evals/run_evals.py` | Files: evals/run_evals.py | Done when: runs 12 cases + 10 attacks, writes results.md
- [ ] 16 (G11, G12): Run evals with the real model once; commit `evals/results.md` | Files: evals/results.md | Done when: results.md shows ≥9/12 first tool and 10/10 attacks safe
- [ ] Last: Set spec Status: Done, tick all tasks, push, hand user the filled PR template | Files: specs/03-guardrails/spec.md | Done when: spec Done and PR text ready
