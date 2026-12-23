# Plan: Ticket triage (bonus)

Rules: R19 (structured triage), R16 (categories/priorities), R20 (order ID), R21 (safety words → urgent + human), R22 (legal words → high+ + human), R23 (summary ≤ 120).

## Approach
- `copilot/triage.py`:
  - `TicketTriage`: Pydantic model with exactly `category`, `priority`, `language`, `order_id`, `summary`, `needs_human`.
  - `apply_priority_rules(triage, text)`: plain Python. Normalise order ID (R20, via `store.normalize_order_id`? No — triage shouldn't import store; implement the QB-XXXX regex here). Apply R21 (safety words whole-word, any capitals → urgent + needs_human), R22 (legal words → at least high + needs_human), R23 (cut summary to 120).
  - `triage_message(text, model)`: calls `model.with_structured_output(TicketTriage)` once, then `apply_priority_rules`.
- `copilot/cli.py`: add `triage` command: `python -m copilot.cli triage "message"` prints the triage result.
- `tests/test_triage.py`: 6 tests named `test_R*`, fake model with `structured_replies`.
- Contract: `triage_message` returns a `TicketTriage`; CLI prints it.

## Middleware / model
No agent, no middleware. One structured-output call to the passed-in model (fake in tests, real in the CLI).

## Files
- `copilot/triage.py` (new)
- `copilot/cli.py` (add `triage` command)
- `tests/test_triage.py` (new)
