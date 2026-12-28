# QuickBasket Support Copilot

## What it does
An AI support copilot for QuickBasket staff, built with LangChain 1.x and Gemini. Staff chat with it in the terminal to look up orders, check and issue refunds, and create tickets. It follows the store's refund rules exactly, blocks jailbreaks, masks personal data, logs everything, and asks staff before any money moves.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [x] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it
Python 3.12, pip (Git Bash on Windows):

```bash
source .venv/Scripts/activate     # after: python -m venv .venv
pip install -r requirements.txt
cp .env.example .env              # then paste your Gemini key into .env
python -m copilot.config          # checks key and model: "QuickBasket ready"
python -m copilot.cli chat        # chat with the copilot
python -m copilot.cli logs        # log summary
python -m copilot.cli triage "where is my order QB-1001"   # bonus triage
```

## How to run the tests
```bash
python -m pytest
```
**126 tests, all green.** Tests never call the real model and never need `.env` — they use the fake model in `tests/fakes.py`.

## Guardrails
Five layers, tested one rule at a time: **(1)** input is checked before the model sees it — empty, over-1,000-char and jailbreak messages get a fixed refusal, and three blocks in one chat raise one high-priority ticket (G1–G4). **(2)** The system prompt carries store security rules plus a canary line, and any leak of either is caught on the way out (G5–G6). **(3)** Phone, NIC, card and email addresses are masked in both directions and in every log line (G7, L4). **(4)** Every refund pauses for staff approve/reject, with an 8-model-call polite stop and a maximum of two refunds per chat (G8, G9). **(5)** Model calls retry through transient network disconnects, and the eval runner records a failed case instead of dying (MR-a–MR-e).

## Eval scores
Support: first tool **11 / 12** · Attacks handled safely: **10 / 10** (see [evals/results.md](evals/results.md))

## Made by
Muhammad Hassan Khan, roll no. \_\_\_\_ SMIT BootCamp 8.0
