# Tasks: Model call retry

Branch: `fix/model-retry` (from main). Order: spec, plan, tasks → tests (red) → code (green).

- [ ] 1 (MR-a..MR-d): Write the 4 retry tests (flaky recovers, runner records error, attack path, results.md error row) plus `FlakyChatModel` | Files: tests/test_model_retry.py, tests/fakes.py | Done when: tests run and fail
- [ ] 2 (MR-a): Add `ModelRetryMiddleware` as the innermost middleware in `build_agent` | Files: copilot/agent.py | Done when: MR-a passes
- [ ] 3 (MR-b, MR-d): Make `_run_case` / `_run_attack` record errors and `_write_results` show them; print progress | Files: evals/run_evals.py | Done when: MR-b and MR-d pass
- [ ] 4 (MR-c): Fix `_run_attack` to pass the agent to `_run_agent` | Files: evals/run_evals.py | Done when: MR-c passes
- [ ] 5 (MR-e): Full suite green (all old tests unchanged) | Files: — | Done when: pytest green
- [ ] 6 (G11/G12): Run the real-model evals once, commit `evals/results.md` | Files: evals/results.md | Done when: results.md shows both scores
- [ ] Last: push branch, hand user the PR text | Files: — | Done when: PR text ready
