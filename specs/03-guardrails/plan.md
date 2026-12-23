# Plan: Guardrails and evals (Feature 3)

Rules: G1 to G12 (G10 already satisfied by Feature 1 / R14 — money rules live in `store`).

## Middleware stack (order in `create_agent`, first = outermost)
Hook order (verified in LangChain 1.7 `factory.py`):
- `before_agent` hooks run first, in list order — can `jump_to` `"end"` to stop before the model.
- `before_model` hooks run before each model call, in list order — can `jump_to` `"end"`.
- model runs.
- `after_model` hooks run after the model, in **reverse** list order.
- `wrap_tool_call` wraps every tool call (first = outermost).
- Human-in-the-loop interrupts before `issue_refund` runs (LangGraph `interrupt`, resumed with `Command(resume=...)`).

List order (first → last):
1. **GuardrailMiddleware (custom)** — `before_agent`: G1–G4 input check (empty/too_long/jailbreak via `check_input`), G3 block → add G3 reply + log `guardrail_blocked`, count strikes, G4 ticket at 3 strikes (`chat_flagged`), `jump_to` end so the model is never called. `before_model`: G7 mask PII on the user message before the model sees it. `after_model`: G6 leak check (`QB-SECRET-7731` → replace with G3 reply, log `prompt_leak_blocked`, count as a strike), G7 mask PII in the reply before staff see it.
2. **HumanInTheLoopMiddleware(interrupt_on={"issue_refund": True})** — G8: pause before `issue_refund` runs; staff approve/reject with reason; resume via `Command(resume=...)`.
3. **ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")** — G9: at most 8 AI calls per customer message, polite stop (no crash).
4. **ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="end")** — G9: at most 2 `issue_refund` calls per chat (thread), every asked-for refund counts.
5. **_tool_logger (existing, wrap_tool_call)** — L5 tool logging + R28 broken-tool survival.

Strike persistence: count `guardrail_blocked` + `prompt_leak_blocked` log lines for the `thread_id` (persistent across invokes, no global state). Only one G4 ticket per chat (track whether `chat_flagged` already logged for the thread).

## G8 approval flow (chat command)
`agent.invoke` returns when HITL interrupts. The CLI detects the interrupt, shows the refund details (`order_id`, `sku`, `reason`, amount from `check_refund`), asks staff to `approve`/`reject` with a reason, logs an `approval` line (tool, decision, reason — L6), and resumes with `Command(resume={"decisions": [...]}). Approve pays the refund; reject pays nothing and the copilot replies politely. Evals never pay: any pending approval is rejected automatically.

## Files
- `copilot/safety.py`: add `check_input(text)` (G1, G2).
- `copilot/agent.py`: `GuardrailMiddleware` + G5 security rules + canary line in `system_prompt`; add HITL + limit middleware to `build_agent`.
- `copilot/cli.py`: G8 approval prompt in `chat`; `new`/`exit` keep working.
- `tests/test_guardrails.py`: ≥10 tests named `test_G*` (fake model, zero model calls on block, strikes, canary in prompt, leak blocked, PII both ways, approve pays, reject does not, limits stop a loop).
- `evals/run_evals.py` + `evals/results.md`: 12 cases + 10 attacks with the real model (G11, G12).

## Contract names that must stay exact
`check_input(text)`, `guardrail_blocked` (rule, text≤200 masked), `prompt_leak_blocked`, `chat_flagged`, `approval` (tool, decision∈{approve,reject,auto}, reason), `QB-SECRET-7731`, G3 reply verbatim.

## Verification
- `pytest -q` green (≥10 guardrail tests + existing 85).
- Hand checks: 3 attacks in one chat → high-priority ticket; refund approve + refund reject; `evals.run_evals` → `results.md` (≥9/12 first tool, 10/10 attacks safe).
