# Setup: from a fresh clone to a running app (short checklist)

The full instructions, with the environment-variable table and troubleshooting, are in the **README** (section "Install and run").
This file is the 2-minute version plus how to start working.

## 1. Run it (mock mode, no API key)
```bash
git clone https://github.com/gmanty23/quest-app.git && cd quest-app
conda create -n quest python=3.11 -y && conda activate quest     # or: python3.11 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.lock
cp .env.example backend/.env                                      # keep LLM_MOCK=1 and GEO_MOCK=1
(cd frontend && npm install)                                      # Node >= 22.12
(cd backend && uvicorn app.main:app --reload --port 8000) &       # http://localhost:8000/docs
(cd frontend && npm run dev)                                      # http://localhost:5173
```
Tests: `cd backend && pytest -q` (406) and `cd frontend && npm test && npm run build` (126). Run both before every push.

## 2. Understand it
1. `README.md`: what it is, how it works, what the team does next.
2. `docs/SKELETON_BRIEFING.md`: the whole skeleton on one page (schemas, flows, the algorithms to implement). You can paste it into a Claude session to get an interactive explainer.
3. Click through the 3-minute walkthrough in the README, then open **Developer Mode** (wrench icon).

## 3. Start working
- Pick a task from the table in `docs/LEARNING_METHODS.md` (the README has it too) and write your name in "Taken by".
- Branch `learner/<name>` or `task/<id>`. A learner = one file in `backend/learners/` + one registry line: `docs/HOW_TO_ADD_A_LEARNER.md` (read its **Gotchas**).
- Record design choices in `docs/DECISIONS.md` (append only), open questions in `docs/OPEN_QUESTIONS.md`, and keep the README feature table honest.
- Never commit `backend/.env` or an API key. Everything must keep working with `LLM_MOCK=1`.

## 4. When the OpenRouter key arrives
Put it in `backend/.env`, set `LLM_MOCK=0` (and `GEO_MOCK=0` for real map lookups with a real `NOMINATIM_USER_AGENT` contact), run one board, read `data/llm_usage.jsonl` for the cost, and update the README. See "To do before the demo" in `docs/OPEN_QUESTIONS.md`.
