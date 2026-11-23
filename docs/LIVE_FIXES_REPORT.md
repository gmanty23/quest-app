# Live check of the fixes (23 Nov 2026)

> After `docs/LIVE_LEARNERS_REPORT.md` (the first live learner run), the owner asked to fix, in this order: the bandit family
> over-exploiting, mission quality (wrong places; repetitive, generic cards instead of tailored ones), and the same venue
> under two names. Changes: DECISIONS #108–#110. Three REAL runs checked them; their full reports, with every card, are in
> `docs/live_runs/2026-11-23-*.md`. Total cost **$0.13** (of which $0.040 are 4 full missions at ≈ $0.01 each).
> Simulated traveller, one run each: the numbers show direction, not evidence.

| run | traveller | learners × boards | card writer | cost |
|---|---|---|---|---|
| 1 | generic (test seed: museums, temples, cafés… / dislikes night markets, street food) | bandit, al_thompson, fewshot × 4 | gpt-4o-mini | $0.025 |
| 2 | specific (Edward Yang films, *Detention*, Jimmy Liao, Japanese colonial architecture, speakeasy bars, bubble tea history + 3 broad) | bandit, fewshot × 4 | gpt-4o-mini | $0.039 |
| 3 | specific | bandit, fewshot × 4 | **gpt-4.1-mini** | $0.065 |

## 1. Over-exploitation: fixed
Before, by boards 3–4 the bandit family showed 3 "Museum Days" cards. Now (run 1) every bandit / al_thompson board has one
exploit card per favourite (a museum, a café, a temple), and learning still shows: liked share 0.4 → 0.8 (bandit) and
0.4 → 1.0 (al_thompson), θ liked ≈ 1.0 vs disliked 0.39. Learning now decides *which* interests are favourites; it no
longer fills the whole board with one of them.
Still seen: the card writer (gpt-4o-mini) keeps bending tags ("Taste Unique Taiwanese Snacks" at Huaxi Street tagged
Temples & Shrines; Dihua Street tagged Museum Days). gpt-4.1-mini follows the honest-tag rule much better.

## 2a. Wrong places: the reported cases are fixed, one gap is left
- Gone: Jingmei → Shilin, Jiufen → Shengkeng, Jade → MOCA, the Expo Park supercharger, the trail map board. A place answered
  under one name was dropped later under another ("place already seen (as longshan temple)").
- **Left: results named only in Chinese pass unchecked**, because they cannot be compared word by word: "The Red House" →
  小紅厝月經博物館 (a small museum), "Chen San Ding" → 國父百年誕辰紀念館 (Sun Yat-sen Memorial Hall), "Yu Shan Tang" →
  明朝御膳湯, "Taipei Prison" → "The Prison Fellowship". Proposed next fix: ask Nominatim for `namedetails` / use Photon's
  English name and compare that; when there is no Latin name at all, accept only a landmark match.
- **Photon went down during run 3** (connection refused), so lookups fell back to Nominatim with its 6 s per-board budget,
  and many real places came back "not found" (Taipei Guest House, Jing-Mei White Terror Memorial Park…). That made run 3's
  boards short (3–5 cards). Not caused by the fixes (runs 1–2 with Photon up had normal "not found" lists: Fengjia Night
  Market is in Taichung, "Taipei Story Theater" does not exist…), but it shows a robustness gap: one geocoder outage empties
  boards. Proposed: a larger fallback budget when Photon is down, or a second Photon host.
  *Later (same day):* Photon was not down for everyone: it refused **our IP** after bursts of parallel lookups (the owner's
  browser reached it meanwhile). See DECISIONS #115 and #116 (15 s fallback budget, one lookup at a time, live runs keep their cache).

## 2b. Tailored cards: the model matters more than the prompt

| | run 1 (4o-mini, generic) | run 2 (4o-mini, specific) | run 3 (4.1-mini, specific) |
|---|---|---|---|
| generic titles ("Explore / Visit X") | 48–73 % | 48–52 % | **20–30 %** |
| stock phrases in hooks | 0–2 per learner | 2 per learner | 0–1 |
| cards citing a research source | 48–73 % | 39–74 % | **83–85 %** |
| cost per board (quest_batch + retry) | ≈ $0.002 | ≈ $0.002 | ≈ $0.005 |
| quest_batch latency | 25 s | 21 s | **12 s** |

What the cards say (hand review):
- **gpt-4.1-mini** writes the tailored cards the product is about: *Taipei Story*'s cloth shop on Dihua Street, the
  Presidential Office Building "designed by Uheiji Nagano" with its war scars, Taipei Guest House and Zhongshan Hall for
  colonial architecture, the dragon-door / tiger-door ritual and moon blocks at Longshan and Xiahai City God Temple, Michelin
  oyster omelette at Ningxia. Still stretches on *Detention* (a fictional school: it offered NTU as a "filming location",
  228 Park as the "book club spot") — plausible but not verified.
- **gpt-4o-mini** mostly ignores the new rules and invents links: *Detention* "inspired by" Taoyuan Junior High School,
  Shilin Night Market and "the former Taichung Prison"; Elephant Mountain "mirrors Detention's landscapes"; Jimmy Liao
  "installations" at Songshan; a "Taipei Water Park remnant of Japan's colonial era". Titles stay "Explore / Visit / Hike
  the Trails of…".
- Both: the role word leaked into titles ("Probe Rituals at Xingtian Temple", "Wildcard: Snap street art…"). Fixed after the
  runs: `board.clean_title` strips it and both v9 prompts forbid it.
- Headline-sight share stays high (65–91 %) in every run. The metric is a rough proxy (the city's landmark list has 55
  places, not all headline sights), but the "at most 2 famous sights" rule is clearly not followed by either model yet.

**Recommendation: write quest cards with `openai/gpt-4.1-mini`** (`LLM_MODEL`, ≈ 2.5× the board cost, ≈ $0.005 per board,
faster). It is the only one of the two that produces tailored cards; with $4.8 of budget left that is ~900 boards. Not
changed yet: the owner decides (DECISIONS #110).

## 3. Same venue under two names: fixed
0 places came back after an answer in all three runs (2 in the first run). "Place already seen (as …)" and "same place as
another quest" drops show the venue keys at work.

## Still open (not done in this round)
1. Chinese-only geocoder names pass unchecked (§2a): the main source of wrong places now.
2. Geocoder outage empties boards (§2a).
3. Facts are not checked (DECISIONS #79): stretched film / game links remain possible with any model.
4. fewshot / chain_of_thoughts still do not move the candidate pool (they never change θ); with the specific traveller
   fewshot's last boards had 0 liked cards. Design decision for the team (first report, finding 3).
5. The harvested missions from the first run are waiting for the owner's pick before entering the mock bank.
