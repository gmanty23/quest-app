# Decisions log
Append new decisions at the bottom with date and reason. Do not silently change an existing decision.

| # | Decision | Why |
|---|---|---|
| 1 | Frozen LLM via OpenRouter + online bandit in Python; no fine-tuning in M3 | Unit 7 diagnosis: gaps are information and constraints, not capability; keeps user control |
| 2 | LLM does language only; maths, rules, distances, verification in code | Unit 7 §1.3; LLM cannot know user location |
| 3 | Board = 5 cards: 3 exploit + 2 probe; LLM generates 8 candidates (5 exploit + 3 probe) | Professor-era tweak (was 3 cards / 6 candidates) |
| 4 | K = 5 bubbles in the prompt: top-3 by θ + top-2 by 1/√v (Plan A); avoided bubbles in `<avoid_themes>` | PURPLE default K; one transparent exploration mechanism |
| 5 | Unified pointwise update, decay only on the quest's bubbles, clip ±2; no pairwise updates | No double counting |
| 6 | Avoid rule: θ < −0.5 or (d ≥ 2 and θ < 0); d counts only 1-bubble declines, reset on accept | One decline never bans a liked bubble |
| 7 | Promotion: suggested → active at θ ≥ 0.15 or Keep | Single consistent rule |
| 8 | Undo removes the last FEEDBACK event (and its LEARNER_UPDATE) only and replays; accepted mission stays active | Matches "Undo last feedback" |
| 9 | Re-typed avoided bubble → active, d = 0, θ = max(θ, 0.8) | Explicit user statement overrides past inference |
| 10 | Distance via Haversine from a manual "I'm near…" anchor; Nominatim geocoding with cache + city fallback file | No tracking; reliable demos |
| 11 | City is config; POC data Florence, demo Taipei | Professor-facing docs use Florence for now |
| 12 | Default model openai/gpt-4o-mini, fallback anthropic/claude-haiku-5.5 | Cheap, structured output; budget ≤ $40 |
| 13 | Learning methods are plug-ins behind the Learner interface; baselines 0a/0b are plug-ins, not skeleton | Fair comparison |
| 14 | "Fusional" interpreted as fusion of learners (pending professor confirmation) | Federated needs many users |
| 15 | Field Notes stays in the skeleton (Q&A, 👍 counts, question mining) and is identical across learners | Scope; may be added to LLM rankers later |
| 16 | Lovable POC kept in `reference/lovable-poc/` (read-only); `frontend/` built fresh copying its look; screenshots in `docs/screenshots/` | POC has hard-coded data and scripted interactions that must not leak into the real app |
| 17 | Skeleton implements NO learning method; placeholder learner `passthrough` (LLM order, p = None, no update) | Team wants every method, even baselines, as comparable plug-ins (15 Nov 2026) |
| 18 | Bandit (plug-in A) is task T1, taken by the skeleton owner right after the skeleton | Owner knows the maths; test vectors ready |
| 19 | Work is a task list to pick from (LEARNING_METHODS §Task list), not a fixed per-person split | Team decides later |
| 20 | No OpenRouter key yet: placeholder, LLM_MOCK=1 default, real path implemented but untested | Key pending |
| 21 | All prompts are versioned DRAFT templates tagged TODO(prompt-review), indexed in docs/PROMPTS.md | Must be reviewed by the team; comparable eval runs |
| 22 | README.md documents every feature with status and how to try it; updated in the same commit | Team hand-off and report |
| 23 | POC screenshots+comments PDF in docs/screenshots/; summarised once into docs/POC_NOTES.md, PDF opened only for visual detail | Saves context/tokens |
