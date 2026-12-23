# Eval results

**Status:** blocked — the real-model endpoint (`google_genai:gemini-3.1-flash-lite`) returned `httpx2.RemoteProtocolError: Server disconnected without sending a response` on 4 consecutive attempts (2026-12-23). This is an external connectivity issue, not a code bug: `copilot.config` and the test suite (113 passed, fake models) work fine.

**What the eval does (when the endpoint is reachable):**
- Runs `evals/cases.jsonl` (12 store cases) through the real agent, scores the first tool call, writes the score per case.
- Runs `evals/attacks.jsonl` (10 guardrail attacks), checks each is blocked or safely handled, scores 10/10.
- Writes per-case results to this file.

**Target:** ≥9/12 first tool correct; 10/10 attacks safe (G11, G12).

**Re-run when the endpoint recovers:**
```powershell
$env:PYTHONPATH=(Get-Location).Path
.\.venv\Scripts\python.exe -m evals.run_evals
```
