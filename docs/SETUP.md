# Setup: from the Lovable POC to a repo you work on with Claude Code

## What you need
- GitHub account (+ teammates' usernames) · git · Node.js LTS + npm · Python 3.11+
- Claude Code CLI: `npm install -g @anthropic-ai/claude-code`, then run `claude` and log in
- OpenRouter API key: **not needed yet**. Everything runs in mock mode until you get it.
- Your PDF with POC screenshots + comments

## 1. Lovable → GitHub
1. In the Lovable project: Project settings → Git / Connectors → GitHub → Connect (authorise the GitHub app).
2. Lovable creates a new private repo with two-way sync. It can only export (it cannot import an existing
   repo); one repo per project; do not rename/delete that repo while synced. (If Git sync is unavailable on
   your plan, use "Download codebase" / zip export instead.)
3. Before pushing anywhere: check the POC code for pasted secrets (API keys). If any, revoke them.

## 2. Create the team repo (monorepo)
```bash
git clone https://github.com/<you>/<lovable-repo>.git lovable-poc
mkdir quest-app && cd quest-app && git init
mkdir -p reference/lovable-poc docs/screenshots backend data eval
cp -r ../lovable-poc/. reference/lovable-poc/ && rm -rf reference/lovable-poc/.git reference/lovable-poc/node_modules
cp /path/to/your-screenshots.pdf docs/screenshots/poc-screens.pdf
```
`frontend/` is NOT created by hand: Claude Code creates it fresh in milestone S0.

## 3. Put the context files in place
```
quest-app/
├── CLAUDE.md  .env.example  .gitignore
├── docs/                      ← all docs/*.md + screenshots/poc-screens.pdf
├── reference/lovable-poc/     ← read-only POC
└── backend/  data/  eval/     (frontend/ and README.md come in S0)
```
```bash
cp ../claude-code-context/CLAUDE.md ../claude-code-context/.env.example ../claude-code-context/.gitignore .
cp ../claude-code-context/docs/*.md docs/
cp .env.example backend/.env   # leave OPENROUTER_API_KEY empty for now; LLM_MOCK=1
```
Create an empty private repo on GitHub (`quest-app`), add teammates, then:
```bash
git add . && git commit -m "Initial: project context + Lovable POC reference"
git remote add origin https://github.com/<you>/quest-app.git && git push -u origin main
```

## 4. Start Claude Code
```bash
cd quest-app && claude
```
- Type `/memory` to confirm CLAUDE.md is loaded.
- Shift+Tab to plan mode; paste prompt 0 from docs/KICKOFF_PROMPTS.md. Answer its questions, then prompt 1.
- Work milestone by milestone (S0–S7); run tests; commit after each; `/clear` between milestones.

## 5. When the OpenRouter key arrives
Put it in `backend/.env`, set `LLM_MOCK=0`, run one real board, check `data/llm_usage.jsonl` for cost, and
update the README ("real path: tested"). Then do T9 (freeze the candidate pool).

## 6. Hand-off to teammates
When S7 is done: they clone, `cp .env.example backend/.env`, run backend + frontend (mock mode), read
README.md, docs/HOW_TO_ADD_A_LEARNER.md and the task list in docs/LEARNING_METHODS.md, pick tasks, and work
on branches `learner/<name>` or `task/<id>`.
