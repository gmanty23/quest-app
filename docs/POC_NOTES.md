# POC notes (text version of docs/screenshots/poc-screens.pdf)
Source: 9-page PDF, Figs 1–12, Lovable POC for a hypothetical Florence trip (code: `reference/lovable-poc/`).
Open the PDF only for visual details (badge art, spacing). **Everything in the POC is scripted/fake data**
(fixed quests, setTimeout "AI", canned toasts); keep the look, take all data from the API.
`docs/SKELETON_SPEC.md` wins on any disagreement. Decisions that refine this file: `DECISIONS.md` #24–#44.

## Global look
- Mobile column (max-w-md). Warm off-white background, terracotta primary (oklch 0.56 0.16 40), white glass
  cards (`rounded-3xl`, soft primary-tinted shadow, backdrop blur). Font Manrope.
- Small uppercase wide-tracked "eyebrow" labels above titles.
- Floating glass bottom nav with 3 tabs: **Quests · Passport · Trip DNA** (lucide Map / BookOpen / User).
- Chips: rounded-full, primary/10 background, primary text.
- Bottom sheets: rounded-t-3xl with a grab handle.
- Field-note colours: LORE terracotta, HINT amber, SURVIVAL blue.

## Fig 1 — Trip DNA (top): Traveler Profile
- **Purpose:** who the traveller is: an AI archetype + pinned favourite badges.
- **Elements:**
  - Eyebrow "TRIP DNA"; avatar; "Traveler Profile"; subtitle "Alex M. · Florence, Day 1".
  - "YOUR ARCHETYPE" card: sparkle icon, title ("Cultural Adventurer"), 2–3 sentence bio.
  - "TRAVELER SHOWCASE (PINNED)": a row of circular badges with captions, including badges from other trips.
- **Our comment:** the archetype is chosen by the AI after interacting with the user; pinned missions are the
  favourites, selected for everyone to see.
- **Keep:** the layout.
  - Archetype via `POST /archetype` (title ≤ 4 words, 2-sentence bio), **only from a "Refresh archetype"
    button** (never automatic), with a hint when `archetype_needs_refresh`.
  - Showcase = stamps with `pinned` from `GET /state`.
- **Change:** no hard-coded name, avatar or day. Name is `profile.display_name` (seed "Alice M."), initials
  avatar, no "Day N". Badges are drawn in code (lookup by primary bubble/category + LLM `badge_motto`); no AI images.

## Fig 2 — Trip DNA (bottom): battery, loadout, input, past trips
- **Purpose:** edit the current trip's interests and today's social energy; switch trips.
- **Elements:**
  - "TODAY'S SOCIAL BATTERY": 3-stop slider (Observer / Explorer / Connector).
  - "ACTIVE LOADOUT: FLORENCE": bubble pills with × (Museum Days, Quiet Cafés, Scenic Walks, Local Markets,
    Renaissance Architecture, AC2 Locations, Soccer & Local Teams, Avoid Tourist Traps).
  - Textarea "Tell your AI guide what you want to focus on…" + mic; "✨ Update DNA"; "+ Create New Trip".
  - "PAST TRIP LOADOUTS" (Kyoto "Temples, tea houses & quiet gardens", A Coruña) with "LOAD >".
- **Our comment:** trip DNA as idea bubbles that can be deselected; old trips visible; more input by voice or text.
- **Keep:**
  - Slider → `POST /settings {battery}`.
  - × → `POST /bubbles/{id}/drop` (removes the bubble from THIS trip, no negative meaning; Undo toast). Each trip owns its set; a new trip is blank or loads another trip's set (DECISIONS #56–#57).
  - Text → `POST /dna/text` (`bubble_extract`). "Update DNA" only submits text.
  - Create/Load → `POST /trips` (city picked from `data/cities/*` + a name).
- **Change/add:**
  - Show bubble status: active · **suggested** (Keep, with a "Because you like X" line) · **avoided** (Restore). These are not in the POC. Bubbles are grouped in coloured **theme sections** (DECISIONS #61); a synonym of an existing bubble is merged into it (#62).
  - New bubbles appear in the background (`bubble_suggest`, DECISIONS #44); the tab refetches on focus and
    marks new ones.
  - Past trips come from state.
  - Voice is out of scope (mic hidden; README "planned").
  - Negative typed interests ("Avoid Tourist Traps") become `avoided / user_explicit` bubbles.

## Figs 3–4 — Quests: Discovery board
- **Purpose:** the mission board.
- **Elements:**
  - Eyebrow "FIRENZE · TOSCANA", title "Florence Field Guide", map toggle (top right).
  - Segmented control **Discovery | Active Missions (count)**.
  - Cards: title, 2 emoji tag chips (🧪 Science, ✨ Relaxed Pace; 🎮 Pop Culture, 🏛 Architecture), "Main Mission: …",
    collapsible "Story & Context" (story + subquests), "✓ Accept Mission" and "× Decline".
  - Floating **Refresh** and **⚡ Replan**.
  - No fit %, no role.
- **Our comment:** AI-made missions with the main quest (subquests appear when Story & Context is open);
  accept/decline; refresh for new missions; replan when constraints change (raining, tired…).
- **Keep:** card layout, collapsible, buttons. Data from `GET /board`; actions via `POST /feedback`.
- **Change:**
  - Exactly 5 cards: 3 exploit + 2 probe, with a role label. Answered cards leave the board.
  - Badge "Because: A + B" or "Testing: C", built in code.
  - Fit estimate, labelled "fit estimate", or "No estimate (no learning method selected)".
  - Chips = the quest's bubble names, with icons from a code lookup.
  - Neighbourhood + "x km from <anchor>", or "Set where you are".

## Fig 5 — Decline sheet
- **Elements:** "Why pass on this?" with chips Too expensive · Too far · Not interested · "+ Add custom reason".
- **Our comment:** the feedback page when Decline is selected.
- **Skeleton:** `POST /feedback {kind: decline, reason, custom_text?}`.
  - Not interested → y = 0.
  - Too far / too expensive → y = null + session constraint.
  - Custom text → the `decline_reason` LLM classifier.
  - Added chips: Raining, Too tired, Too social for today (battery −1). Plus **"Frequent constraints"** chips
    from `profile.constraint_library`.
  - Every reason must actually decline the card. In the POC only "Too expensive" works.

## Fig 6 — Replan sheet
- **Elements:** "What's the situation?" with chips 🌧 Raining · 🔋 Tired · 🛍 Want to Shop · "+ Add another reason…".
- **Our comment:** the replan tab alters the constraints.
- **Skeleton:** `POST /settings {constraints}` → new board. Constraints never change taste.
  - Constraints are **open-ended**: any free text becomes a constraint. Known kinds map to hard filters
    (raining → indoor only; tired / too far → ≤ 1.0 km, needs the anchor; too expensive → budget only);
    everything else is a soft hint in the quest_batch prompt.
  - Used constraints are saved in `profile.constraint_library` and offered as "Frequent constraints" chips.
  - Chips are toggles, persist in the trip until removed (`CONSTRAINT_REMOVED`). The POC couldn't remove
    them, and all chips except Raining were a plain refresh there.

## Fig 7 — Active Missions
- **Elements:**
  - "Active Missions (1)".
  - Card (e.g. "Artisan Leather Hunt", 🛍 Local Goods, 🧵 Artisan) with Main Mission and Story & Context.
  - Field-notes book button (top right).
  - "SUBQUESTS" checklist (3 round checkboxes).
  - "🏆 Complete Mission"; "× Abandon Quest".
  - Several missions can be active at once.
- **Our comment:** accepted missions with subquests to finish and the field-notes button.
- **Keep:** all of it, with data from `GET /state`.
  - Complete opens Fig 12.
  - Abandon opens a reason sheet (optional; same rules as Decline) and removes the mission. It can teach the
    learner (`MISSION_ABANDONED` + `FEEDBACK kind=abandon`).
  - Subquest ticks are client-side only (localStorage).
  - Drop the POC's quest-specific extras (trivia gate, "Request More Art Styles", "Generate More Subquests").

## Fig 8 — Field Notes & Intel drawer
- **Elements:**
  - Bottom drawer: book icon, "Field Notes & Intel", subtitle = quest title.
  - Accordion of notes (one open at a time). Each has a coloured left border, a category label (LORE / HINT /
    SURVIVAL), a short title (e.g. "The Real Pazzi Conspiracy"), body text and a "👍 Helpful" pill.
  - Input "Ask your guide about this spot…" + mic + send.
- **Our comment:** info split into bubbles that are easy to traverse; some generated by the AI from trip DNA,
  preferences and mission knowledge; input to ask for more.
- **Keep:** drawer, colours, accordion, Helpful, ask box.
  - Notes come from the candidate's `field_notes` (each has a `title`).
  - Helpful → `POST /field-notes/helpful` (helpful_counts; the POC never saved it).
  - Ask → `POST /field-notes/ask` (`field_note_answer`, logged as `FIELD_NOTE_ANSWERED`). The answer is added
    as a note; an extracted bubble becomes suggested.
- **Change:** the POC answer was canned (one quest only). No mic.

## Fig 9 — Map view
- **Elements:**
  - "Firenze · Simulated map": a hand-drawn SVG with Arno and landmark labels (San Lorenzo, Santa Maria del
    Fiore, Piazza della Signoria, Ponte Vecchio, Oltrarno).
  - Discovery pins (white, MapPin) and Active pins (filled orange, Star).
  - A fixed "you are here" dot.
  - Tapping a pin opens a preview card with Accept/Decline (discovery) or "View Mission Details" (active).
- **Our comment:** map view of nearby missions.
- **Change:** react-leaflet + OSM tiles, with pins at verified lat/lng.
  - Discovery = board cards; Active = active missions.
  - Anchor marker; tap the map to set "I'm near…" (`POST /settings {anchor}`); also a landmark dropdown.
  - Keep the preview card behaviour.

## Fig 10 — Passport: Active Journal
- **Elements:**
  - Eyebrow "PASSPORT · COLLECTED MOMENTS"; "Active Journal: Florence"; "✨ 7 stamps".
  - 2-column grid of circular wax-seal badges (AI art, "QUEST COMPLETED" ring, scene, motto) with captions.
- **Our comment:** a journal with the badges of finished missions.
- **Skeleton:** stamps from `GET /state`, filtered to the current trip's city. Badges are drawn in code (icon +
  colours from the lookup, title, `badge_motto`).

## Fig 11 — Journal entry
- **Elements:**
  - "JOURNAL ENTRY" + close; large badge; title; "Florence · A collected memory"; stars.
  - Photo.
  - "PERSONAL NOTE" in italic serif.
  - "☆ Pin to Showcase" toggle.
  - In the POC code there is also an "AI Cultural Insight" box below the fold.
- **Our comment:** summary and log after selecting a badge.
- **Skeleton:** a read-only stamp view and a Pin toggle (`POST /stamps/{id}/pin|unpin`). No insight box (not in
  the spec); show `badge_motto` and the place instead. No photo for now.

## Fig 12 — Mission Accomplished
- **Elements:** trophy; "Mission Accomplished!"; 5 stars; textarea "Add a personal note for your Passport…";
  "📷 Add Photo"; "👍 Save to my preferences"; "Save to Passport".
- **Our comment:** feedback after finishing a mission.
- **Skeleton:** `POST /missions/{quest_id}/complete {stars, note, save_pref, pin}`.
  - y = 1 if save_pref, else (stars−1)/4; neither → no FEEDBACK event (the stamp is still created).
  - The note always goes to `bubble_extract` (source `passport_note`) → suggested bubbles.
  - Photo is **planned** (button hidden). The POC's photo was a boolean and "Save to my preferences" was a
    canned toast.

## Required by the skeleton but absent from the POC
- "I'm near…" anchor.
- Role, Because/Testing badge and fit estimate on cards.
- Suggested/avoided bubbles with Keep/Restore; background bubble suggestions.
- Undo of the last feedback.
- Removable, open-ended constraint chips + frequent-constraints library.
- Developer Mode drawer (plain language by default, Technical switch): Overview / Interests / Last board / Activity / System tabs (DECISIONS #65).
- "Why this quest?" (ⓘ on cards) and interest info (ⓘ on pills): user-facing explanations.
- MOCK badge when `LLM_MOCK=1`.

## Initial city
Taipei is the initial city (Florence is the POC's city and is kept as a second config). Profile name "Alice M.".
