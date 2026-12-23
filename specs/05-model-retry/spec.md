# Spec: Model call retry (bug fix found during evals)

- Feature: 05 Model call retry (network resilience)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
A transient network disconnect during a real model call must not kill a chat or an eval run. The agent retries the same model call with backoff; when the endpoint stays down, the eval runner records the failed case and still writes results.md.

## 2. User stories
- As staff, I want a chat to survive a one-off "Server disconnected" blip, so my conversation continues without retyping.
- As the developer running evals, I want one dead case recorded as an error instead of killing all 22 cases, so I always get results.md.

## 3. Rules
- The real endpoint sometimes drops the connection with no response (httpx `RemoteProtocolError`). It happened repeatedly on 2026-12-23 and then worked again: it is transient.
- Each model call is retried up to 3 times with exponential backoff (about 1s, 2s, 4s, with jitter) before giving up.
- Retries wrap only the model call itself: guardrails, staff approval and the call limits run once per model call, not once per attempt.
- A blocked input is never retried (the model is never called).
- Staff approval interrupts are never retried (they are decisions, not failures).
- After all retries fail, the error rises to the caller. The eval runner catches it per case, records it and continues; results.md is always written.
- Bug fix: the eval runner's attack path must run the agent it built.

## 4. Acceptance criteria
- MR-a: Given a model that fails once then succeeds, when the agent runs, then the reply comes back and the failed attempt happened (it was retried).
- MR-b: Given the runner's agent always fails, when a case runs, then an error result is recorded and no exception escapes.
- MR-c: Given one attack line, when the attack runs, then its result is recorded (the agent it built is used).
- MR-d: Given results containing an error row, when results.md is written, then the error text appears in it.
- MR-e: Given the whole test suite, when pytest runs, then every existing test still passes (guardrails, limits, approval unchanged).

## 5. Edge cases
- Interrupts (staff approval) must pass through untouched: the retry layer never retries them.
- A model that always fails: the eval finishes with error rows rather than hanging or crashing.

## 6. Not included
- The real endpoint itself (external); this fix only makes us resilient to it.
- Retrying tool calls (tools are local and instant).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Retry how many times? | 3 retries with backoff: enough for a blip, short enough to fail fast when the endpoint is down. |

## 8. Change log
- v1 (2026-12-23): first version, found while running the G11 evals.
