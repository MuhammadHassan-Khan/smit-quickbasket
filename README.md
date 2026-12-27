# QuickBasket Support Copilot

<!-- Fill this in at the end. Keep it short. -->

## What it does
Write 2 or 3 lines.

## Features
- [ ] Project setup
- [ ] Feature 1: Store tools and privacy
- [ ] Feature 2: Support chat agent and logs
- [ ] Feature 3: Guardrails and evals
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it
```bash
python -m copilot.cli chat
python -m uvicorn copilot.api:create_app --factory --port 8000
```
The first starts the terminal copilot. The second starts the customer backend **and** serves the web chat: open `http://127.0.0.1:8000/` in a browser and log in (for example C-101 with the last 4 digits 4567). Staff work the ticket queue in another terminal with `python -m copilot.cli staff tickets`.

## How to run the tests
```bash
python -m pytest -q
```

## Guardrails
Write 3 to 5 lines: which layers protect the copilot.

## Eval scores
Support: first tool _ / 12 (triage _ / 12 if built) · Attacks handled safely: _ / 10 (see evals/results.md)

## Made by
Your name, roll no. SMIT BootCamp 8.0
