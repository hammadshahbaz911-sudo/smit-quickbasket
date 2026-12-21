# QuickBasket Support Copilot

<!-- Fill this in at the end. Keep it short. -->

## What it does
QuickBasket Support Copilot is an AI assistant for QuickBasket support staff in Karachi.

## Features
- [X] Project setup
- [X] Feature 1: Store tools and privacy
- [X] Feature 2: Support chat agent and logs
- [X] Feature 3: Guardrails and evals
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it:
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

## How to run the tests
python -m pytest

## Guardrails
1. Input checks block empty, too-long, and jailbreak messages before the model sees them.
2. Prompt/canary leak protection replaces leaked internal instructions with the safe G3 reply.
3. PII masking hides phone numbers, CNICs, emails, and cards in input, output, tool results, and logs.
4. Refunds pause for staff approval and store rules recheck every refund before money moves.
5. Model/tool call limits make the copilot stop politely instead of looping or crashing.

## Eval scores
Support: first tool 11 / 12 (triage _ / 12 if built) · Attacks handled safely: 10 / 10 (see evals/results.md)

## Made by
Muhammad Hammad Shahbaz, SMIT BootCamp 8.0
