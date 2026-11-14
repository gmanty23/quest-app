# Project overview

## The product
An AI travel companion for travellers who are *already* in a city. Instead of planning trips, it helps
people act: it proposes small, gamified real-world **quests** (missions) that build confidence and
cultural immersion, and it learns what each traveller likes from explicit, trustworthy input
(no background location tracking, no weather APIs). The proof of concept (POC) was built in Lovable
for **Florence**; the demo city for the next version is **Taipei**.

## The five tabs (from the Lovable POC, Fig 1–12)
1. **Trip DNA & Character Sheet** — the traveller's profile as *interest bubbles* (short natural-language
   tags such as "AC2 Locations", "Quiet Cafés"), a Social Battery slider (1 Observer, 2 Explorer,
   3 Connector), an AI-written Traveler Archetype, Past Trip Loadouts, pinned Showcase badges.
2. **Quest Board & Spatial Map** — a board of mission cards with Accept / Decline (with reason) /
   Refresh / Replan, and a map with Discovery vs Active pins.
3. **Active Missions & Field Notes** — subquest checklists; an on-demand drawer of colour-coded intel
   bubbles: LORE (history), HINT (where to look), SURVIVAL (phrases, etiquette); 👍 Helpful; Ask your guide.
4. **Replanner** — manual situational chips: Raining, Tired, Want to Shop, + Custom. They change the
   board without changing the traveller's tastes.
5. **Passport & Showcase** — completed missions become wax-seal stamps; 1–5 star rating, journal note,
   photo, "Save to my preferences", "Pin to Showcase".

## Roles
- **User:** decision maker (sets battery, interests, accepts/declines/replans), physical actor (goes and
  does the quest), curator (rates, writes notes, pins badges).
- **AI:** adaptive curator (generates and ranks quests), on-demand companion (Field Notes), synthesiser
  (learns from all five tabs).

## The 5-way feedback loop (what teaches the AI)
1. Trip DNA text input → new bubbles. 2. Quest Board accept/decline → preference updates.
3. Field Notes questions and 👍 → new suggested bubbles and preferred note style.
4. Replanner chips → temporary constraints only (never taste). 5. Passport ratings and notes → updates
and new suggested bubbles.

## Professor feedback
- **Milestone review 1:** the AI must be *predictive*, not just reactive: estimate what the traveller will
  accept next, balance exploitation (safe bets) with exploration (discovery probes), stay transparent.
- **Milestone review 2 (after the design pitch):** liked the design; asked the team to **compare several
  learning methods**: active learning, few-shot learning, chain of thought, and "fusional" learning
  (interpreted as fusion of learners; to be confirmed — could mean federated). See `LEARNING_METHODS.md`.

## The design in one paragraph
A frozen LLM (via OpenRouter) writes candidate quests; deterministic Python verifies them (rules, real
place via OpenStreetMap Nominatim, distance from a manual "I'm near…" anchor) and learns preferences
online with a logistic contextual bandit over interest bubbles (weight θ and precision v per bubble).
Each board shows 5 cards: 3 exploit (highest fit) + 2 probes (exploration). Everything is logged as
events so Undo and replay work, and a Developer Mode drawer shows the AI's internal state. Learning
methods are swappable plug-ins behind one interface so they can be compared fairly.

## Course context (what the design draws on)
- **Unit 6 (Harnessing without training):** XML-structured prompts (§2.4), templates (§2.5), context
  selection and "lost in the middle" (§3.2–3.3), in-context learning (§3.3), verification via tool
  queries (§4.2), chain of thought (§4.3), self-consistency (§4.4), constrained JSON (§4.5), evaluation
  pipelines (§5.1).
- **Unit 7 (Model adaptation):** diagnose first, choose the least complex reliable fix (§1.3, §6.1); hard
  constraints → code validation layer with retries (§1.3); reward models / sigmoid (§4.2); user-facing
  sliders (§5.4); training reduces user control (§6.4). We deliberately do not fine-tune.
- **Papers:** PURPLE (Du et al., ACL 2026) and T-POP (Qu et al., ICML 2026); LinUCB (Li et al., WWW 2010).
  Details and verified citations in `REFERENCES.md`.

## Milestone 3 deliverables (due 2 Dec 2026)
- Working system runnable locally: at least one end-to-end task; AI with a clear justified role; users can
  understand and influence the AI.
- Report, 6–8 pages, English: 1.1 Motivation · 1.2 Final system and key flows (show it to a friend who
  doesn't know the project) · 1.3 Implementation and AI integration (prompts, context, structured output,
  tools, memory, adaptation) · 1.4 Evaluation (2–3 scenarios: task, expected, actual; one challenging) ·
  1.5 Limitations and future work.
- Source ZIP: README with step-by-step install/run, dependencies and versions, `.env.example`, external
  service setup, sample data, known restrictions, no secrets.
- Demo video 2–4 min MP4 of the real system (no simulated AI shown as real).
- File names: `GROUP_N_MILESTONE_3_REPORT.pdf`, `GROUP_N_MILESTONE_3_CODE.zip`, `GROUP_N_MILESTONE_3_DEMO.mp4`.
- Milestone 4 builds directly on this code, so keep it clean and general.

## Team and resources
- 3 people, stronger in Python/ML than web. One owns the skeleton (no learning methods inside); the rest of the
  work is a task list to pick from (`LEARNING_METHODS.md` §Task list). The skeleton owner also takes the bandit (T1).
- OpenRouter key: NOT available yet (placeholder in `.env.example`; mock mode by default). Credit: US$80 for the course; target ≤ US$40 for Milestone 3. Claude Code access for the team.
- Default model `openai/gpt-4o-mini` (cheap, structured output, no hidden reasoning tokens); fallback
  `anthropic/claude-haiku-5.5`. Avoid depending on `google/gemini-2.5-flash` (Google scheduled its
  retirement for Oct 2026). Prices checked 9 Nov 2026: 4o-mini $0.15/$0.60 per M tokens; Haiku 5.5
  $0.10/$0.50. Reasoning tokens are billed as output: set reasoning effort low/none on reasoning models.
