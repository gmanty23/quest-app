# Kickoff prompts for Claude Code

> **Historical for prompts 0–7:** they were used to build the skeleton, which is finished (see `README.md` and `docs/SKELETON_BRIEFING.md`).
> They are kept as an example of how the work was driven. The prompt that is still useful is **"Next: a learner (task T1)"** at the end.
> Use `/clear` between tasks (CLAUDE.md reloads automatically) and plan mode for anything touching more than ~3 files.

## Historical prompts used to build the skeleton
## 0. Orientation (plan mode)
```
Read CLAUDE.md, then docs/PROJECT_OVERVIEW.md and docs/SKELETON_SPEC.md. Then read
docs/screenshots/poc-screens.pdf (POC screenshots with our comments) and explore reference/lovable-poc/
(read-only Lovable POC). Do not write app code yet. Give me:
1) a short summary of what you understood (product, loop, LLM-vs-code split, Learner interface, and that the
   skeleton has NO learning method — only the passthrough placeholder);
2) a map of the POC screens/components and which SKELETON_SPEC endpoints each one will need;
3) an audit of every hard-coded data or scripted interaction in the POC (file, what it fakes, what replaces it);
4) which components/styles are worth copying into frontend/ as they are, and which need a rewrite;
5) anything in the spec that is ambiguous or contradicts the POC or our PDF comments, as numbered questions.
Then write docs/POC_NOTES.md: a compact text version of the PDF (per screen: purpose, elements, our comments,
what the skeleton must keep/change), so later sessions don't need to reopen the PDF.
```

## 1. Plan the skeleton (plan mode)
```
Propose an implementation plan for milestones S0–S7 in SKELETON_SPEC §12: files to create, order, tests
for each milestone, what is mocked (LLM_MOCK, GEO_MOCK — we have no OpenRouter key yet). Keep the Learner
interface exactly as in §11 and implement no learning method. Wait for my approval before writing files.
```

## 2. S0 + S1: repo and core backend
```
Implement S0 (layout, FastAPI scaffold, config from .env, README skeleton with a feature/status table, fresh
Vite frontend shell copied from the reference look) and S1 (models.py, state.py event log + replay + Undo,
signals.py, explicit user controls). Tests for replay, Undo and signals. Run pytest. Update README.
```

## 3. S2: LLM layer (mock first)
```
Implement S2: llm.py with the OpenAI SDK pointed at OpenRouter, json_schema strict + Pydantic validation,
one retry, fallback model, usage/cost/prompt-version log. Write the 5 prompts as DRAFT templates
(app/prompts/<call>.v1.txt with the DRAFT header, TODO(prompt-review) tags) and docs/PROMPTS.md. Mock
fixtures in tests/fixtures/. The key is a placeholder: everything must work with LLM_MOCK=1; with no key and
LLM_MOCK=0, fail with a clear message. Never print the key. Update README (real path: untested).
```

## 4. S3: verification
```
Implement S3 verifier.py: attribute filters, Nominatim geocoding (1 req/s, User-Agent from env, cache in
data/geo_cache.json, viewbox from city config, fallback landmarks file), Haversine from the anchor.
GEO_MOCK=1 must work offline. Tests with mocked HTTP. Update README.
```

## 5. S4: board end to end
```
Implement S4: learners/base.py (Learner Protocol, History with apply_bubble_deltas, Feedback, registry),
learners/passthrough.py (no scores, LLM order, no-op update), selection.py (K=5 bubbles, select_exploit_probe
with scores=None support), and GET /board running bubble selection → quest_batch → verify → passthrough →
5 cards (3 exploit + 2 probe). Tests: 5 cards, honest roles, seeded determinism. Update README.
```

## 6. S5–S6: API and frontend
```
Implement the remaining endpoints in SKELETON_SPEC §10, then build the screens in frontend/ by copying layout
and components from reference/lovable-poc/ (never its fake data or scripted logic; use docs/POC_NOTES.md) and
wire them to the API. Cards with p = None show "No estimate (no learning method selected)". Add the Developer
Mode drawer and learner selector. Run end to end in mock mode and tell me how to test it by hand. Update README.
```

## 7. S7: hand-off
```
Implement S7: candidate pool saving, background pre-generation, docs/HOW_TO_ADD_A_LEARNER.md (recipe from
LEARNING_METHODS.md, pointing to the task list), eval/ folder stub with README. Do NOT implement any learner.
Final README pass: every feature, status, how to run/test, known limits (no key yet, prompts are drafts).
```

## Next: a learner (task T1, the bandit; adapt the names for any other learner)
```
Read CLAUDE.md, docs/SKELETON_BRIEFING.md (sections 8 and 9.1) and docs/HOW_TO_ADD_A_LEARNER.md. Implement task T1 from docs/LEARNING_METHODS.md:
backend/learners/bandit_ucb.py per SKELETON_SPEC §6 / the briefing's section 9.1, registered as "bandit", with all test vectors in
backend/tests/test_bandit.py. Remember: a new learner object is created for every board and every answer, so keep state in the bubbles
(through hist.apply_bubble_deltas) or recompute it from hist.past. Show me the failing tests before changing any number in the spec.
Update the README feature table and mark T1 done in docs/LEARNING_METHODS.md.
```

## Useful at any time
- "Check docs/DECISIONS.md before changing anything that looks like a design choice."
- "Record this decision in docs/DECISIONS.md with today's date and the reason."
- "Update README.md for what we just changed."
- "Run the tests and summarise failures only."
