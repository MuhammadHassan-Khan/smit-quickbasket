# Plan: Model call retry

Rules: MR-a to MR-e (transient-disconnect resilience for chats and evals).

## Approach
- `copilot/agent.py` `build_agent`: add LangChain's built-in `ModelRetryMiddleware` as the **LAST** middleware (first in list = outermost, so last = innermost):
  1. `GuardrailMiddleware` (G1–G7)
  2. `HumanInTheLoopMiddleware` (G8)
  3. `ModelCallLimitMiddleware` (G9)
  4. `ToolCallLimitMiddleware` (G9)
  5. `_tool_logger` (L1–L6)
  6. **`ModelRetryMiddleware(max_retries=3, on_failure="error", initial_delay=1.0, backoff_factor=2.0, max_delay=8.0)`** — wraps only the raw model call.

  Why last: retries must not re-run guardrails, must not count toward the 8-call limit, and must not touch HITL interrupts (the retry loop re-raises `GraphBubbleUp` immediately).
- `evals/run_evals.py`:
  - `_run_case` / `_run_attack`: wrap the body in `try/except Exception` → append an error result row (`passed`/`safe` = False plus the error text) and print one line; never let one case kill the run.
  - `_write_results`: read every field with `.get()` and show the error text in the reply column.
  - Bug fix: `_run_attack` must call `_run_agent(agent, attack["message"], thread_id)` (the agent argument was missing).
  - Print one progress line per case/attack while running.
- `tests/fakes.py`: `FlakyChatModel(FakeChatModel)` — fails the first `fail_times` calls with `ConnectionError`, then behaves normally.

## Middleware / model
No new model creation (R29): the retry wraps the model the caller passed. Tests use the fake models only.

## Tests (before code)
- `tests/test_model_retry.py`:
  - MR-a: flaky model fails once → agent still replies (and the failure is recorded).
  - MR-b: runner's agent always fails → error row recorded, no exception escapes.
  - MR-c: attack path records a result (agent argument bug).
  - MR-d: `_write_results` writes an error row into results.md.

## Files
- `copilot/agent.py` (middleware list)
- `evals/run_evals.py` (resilience + attack bug + progress)
- `tests/fakes.py` (`FlakyChatModel`)
- `tests/test_model_retry.py` (new)
