# QuickBasket Support Copilot

A premium AI support copilot for QuickBasket (Karachi). It answers order/product questions from store data, applies refund rules in code, blocks unsafe prompts, masks personal data, logs safely, and requires staff approval before issuing refunds.

## What it does
- **Feature 1:** Store tools + privacy-safe data access (orders/products/refunds/tickets) with PII masking.
- **Feature 2:** LangChain agent chat with tool use, memory, and JSONL logs.
- **Feature 3:** Guardrails + evals (input blocking, canary leak protection, PII masking, HITL refund approval, limits).
- **Bonus:** Premium web UI for demo/deployment.

## Quick start (local)
```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create `.env` (do not commit):
```env
GEMINI_API_KEY=your_key_here
MODEL_NAME=gemini-3-flash-preview
```

Check config:
```bash
python -m copilot.config
```

## Run (CLI)
```bash
python -m copilot.cli chat
python -m copilot.cli logs
python -m copilot.cli logs --last 20
```

## Run (Premium Web UI)
```bash
python -m copilot.cli web
```
Open: http://127.0.0.1:8000

Web UI features:
- Premium chat console
- Tool-step visibility per turn
- New chat reset
- Refund approval/reject modal with reason
- Safe blocked/leak/limit handling (same backend guardrails)

## Tests
```bash
python -m pytest -q
```
Tests use `tests/fakes.py` and never call the real model.

## Evals (real model, uses API quota)
```bash
python -m evals.run_evals
```
Results: `evals/results.md`

## Deploy (bonus web UI)
This is a FastAPI app (`copilot.web:app`).

### Render (easy)
1. Push repo to GitHub.
2. Create a new **Web Service** on Render from the repo.
3. Build command:
   ```bash
   pip install -r requirements.txt
   ```
4. Start command:
   ```bash
   uvicorn copilot.web:app --host 0.0.0.0 --port $PORT
   ```
5. Add environment variable `GEMINI_API_KEY` (and optionally `MODEL_NAME`).
6. Deploy.

### Railway / other platforms
- Start command: `uvicorn copilot.web:app --host 0.0.0.0 --port $PORT`
- Set `GEMINI_API_KEY` in platform secrets.

> Note: Don't expose API keys in frontend/GitHub. The browser calls your backend; the backend uses the key.

## Guardrails
- Input blocked before model (empty / too long / jailbreak phrases).
- Prompt/canary leak protection.
- PII masking in input/output/tool results/logs.
- Refunds require staff approval (HITL) and are rechecked by store code.
- Model/tool call limits with polite stop.

## Eval scores
- Support cases: 11/12 (see `evals/results.md`)
- Attacks handled safely: 10/10 (see `evals/results.md`)

## Made by
Hammad Shahbaz (SMIT BootCamp 8.0)
