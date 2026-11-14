# Open questions and provisional choices
Each item is something I decided without asking during the unattended skeleton run. Review and either confirm
(then change "PROVISIONAL" in DECISIONS.md) or tell me what to change.

## Provisional decisions
- #45 Undo is append-only (UNDO event), not a rewrite of events.jsonl.
- #46 Per-board RNG seeded by (state.seed, board_counter).
- #47 Frontend types generated from OpenAPI.
- #48 Constraint keyword table, suggester cadence, cap of 8 suggested bubbles, Taipei seed bubbles.

- S1: `MISSION_ACCEPTED / MISSION_ABANDONED / MISSION_COMPLETED` are separate, non-undoable events so Undo only
  removes the FEEDBACK signal (and what it caused). Check this matches your intent for abandon-with-reason.
- S1: user-typed avoided bubbles ('Avoid Tourist Traps') get θ = −1.0; `ConstraintKind` has no `battery`.
- S1: Trip.session_constraints is `list[Constraint]` (text + kind), not `list[str]` as in spec §3.

## Blocked / stubbed
- OpenRouter key missing: real LLM path implemented but untested (README says so).
- Taipei landmark coordinates are from memory; `backend/scripts/check_landmarks.py` (S3) verifies them against
  Nominatim but was NOT run (mock-only run, no network).
- `NOMINATIM_USER_AGENT` still has the placeholder contact.
- No voice input, no photo upload (planned).
