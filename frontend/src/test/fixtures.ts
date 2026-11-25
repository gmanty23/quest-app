import type { Bubble, Candidate, Card, StateView, Stamp, SubquestProof, Trip, TripStampStyle, Trophy } from "@/lib/types";

export function makeCandidate(i: number, over: Partial<Candidate> = {}): Candidate {
  return {
    quest_id: `q${i}`, title: `Quest ${i}`, place_query: `Place ${i}`, neighborhood: `Hood ${i}`,
    bubble_ids: ["b_night_markets"], llm_role: "exploit", summary: `Summary ${i}`, main_mission: `Do thing ${i}`,
    subquests: [`Step A${i}`, `Step B${i}`, `Step C${i}`], indoor: false, social_level: 2, cost_tier: "budget",
    badge_motto: `Motto ${i}`, field_notes: [
      { type: "LORE", title: `Lore ${i}`, text: `Lore text ${i}`, source_ids: [] },
      { type: "HINT", title: `Hint ${i}`, text: `Hint text ${i}`, source_ids: [] },
      { type: "SURVIVAL", title: `Survival ${i}`, text: `Survival text ${i}`, source_ids: [] },
    ], lat: 25.03 + i / 1000, lng: 121.5, distance_km: null, osm_name: `OSM ${i}`, new_tag: null,
    hook: `Hook ${i}`, lore: `Lore ${i}`, has_details: true, inferred_bubble_ids: [], angle: "", sources: [], venue_keys: [], photo_prompts: [], est_min: 45, est_max: 60, talk: false, step_phrases: [], place_approx: false, ...over, // a candidate whose full mission is written (P4)
  };
}

/** Cards 1-3 exploit, 4-5 probe, 6 the wildcard ("Something new"), like a real board (Phase 2 P3). */
export function makeCard(i: number, over: Partial<Card> = {}): Card {
  const role = i <= 3 ? "exploit" : i <= 5 ? "probe" : "wildcard";
  if (role === "wildcard") {
    return {
      candidate: makeCandidate(i, { llm_role: "wildcard", bubble_ids: [], new_tag: "Hot Springs" }),
      role, p: null, u: null, why: "Something new: Hot Springs", ...over,
    };
  }
  return {
    candidate: makeCandidate(i, { llm_role: role, bubble_ids: [role === "exploit" ? "b_night_markets" : "b_museum_days"] }),
    role, p: null, u: null, why: role === "exploit" ? "Because: Night Markets" : "Testing: Museum Days", ...over,
  };
}

export function makeBubble(id: string, name: string, over: Partial<Bubble> = {}): Bubble {
  return { id, name, theta: 0.8, v: 1, d: 0, status: "active", origin: "user_explicit", created_at: "", theme: "other", aliases: [], related_to: [], because: "", probe_hold: false, ...over };
}

export const THEMES = [
  { id: "food", label: "Food & Drink", color: "#b45309" }, { id: "culture", label: "Culture & History", color: "#7c2d12" },
  { id: "nature", label: "Nature & Outdoors", color: "#166534" }, { id: "nightlife", label: "Nightlife & Social", color: "#4c3a8a" },
  { id: "shopping", label: "Shopping & Crafts", color: "#be185d" }, { id: "wellness", label: "Wellness & Relax", color: "#0e7490" },
  { id: "city", label: "City & Architecture", color: "#1d4ed8" }, { id: "other", label: "Other", color: "#78716c" },
];

export function makeBubbles(): Trip["bubbles"] {
  const bs = [makeBubble("b_night_markets", "Night Markets", { theme: "nightlife" }), makeBubble("b_museum_days", "Museum Days", { theme: "culture" }),
    makeBubble("b_avoid_tourist_traps", "Avoid Tourist Traps", { status: "avoided", theta: -1 })];
  return Object.fromEntries(bs.map((b) => [b.id, b]));
}

export function makeTrip(over: Partial<Trip> = {}): Trip {
  return {
    trip_id: "trip_1", name: "Taipei", city: "taipei", created_at: "", bubbles: makeBubbles(), dropped: [], archetype: null,
    archetype_needs_refresh: false, top3_ids: [], anchor: null, session_constraints: [], social_battery: 2,
    adaptability: "balanced", mobility: "city", learner: "passthrough", seen_places: [], seen_points: [], active_missions: [], proofs: [], mission_started: {}, ...over,
  };
}

export function makeStamp(i: number, over: Partial<Stamp> = {}): Stamp {
  return {
    quest_id: `q${i}`, title: `Quest ${i}`, city: "taipei", stars: 4, note: `Note ${i}`, pinned: false,
    badge_motto: `Motto ${i}`, primary_bubble_id: "b_night_markets", neighborhood: `Hood ${i}`, osm_name: `OSM ${i}`,
    talk: false, started_at: "", completed_at: "", trip_id: "trip_1", art: {}, ...over,
  };
}

/** A trip's stamp style as backend/app/stamp_art.py picks it (DECISIONS #126). */
export function makeTripStyle(over: Partial<TripStampStyle> = {}): TripStampStyle {
  return {
    trip_id: "trip_1", city: "taipei", city_label: "Taipei", shape: "round", border: "perforated", font: "grotesk",
    palette: "harbour", ink: "#1f5f6b", paper: "#f6efe0", accent: "#e4572e", ink_words: "deep teal and tomato red",
    art_style: "a hand-carved linocut print with bold, confident lines", ...over,
  };
}

export function makeState(over: Partial<StateView> = {}): StateView {
  return {
    profile: {
      display_name: "Alice M.",
      helpful_counts: { LORE: 0, HINT: 0, SURVIVAL: 0 }, stamps: [],
      constraint_library: [], destination_chosen: true, interests_asked: true, ai_stamps: true,
    },
    trip: makeTrip(), trips: [{ trip_id: "trip_1", name: "Taipei", city: "taipei", created_at: "", n_bubbles: 3, n_stamps: 0, archetype_title: null, bubble_names: ["Night Markets", "Museum Days"], proofs: [] }],
    board: [1, 2, 3, 4, 5, 6].map((i) => makeCard(i)), board_accepted: [], board_meta: { board_id: 1, learner: "passthrough" },
    active_missions: [], extra_notes: {}, cities: ["taipei", "tokyo"],
    landmarks: [{ name: "Taipei 101", lat: 25.0339, lng: 121.5645, neighborhood: "Xinyi" }, { name: "Longshan Temple", lat: 25.0372, lng: 121.4999, neighborhood: "Wanhua" }],
    city_center: { lat: 25.0478, lng: 121.517, label: "Taipei" }, llm_mock: true, geo_mock: true, can_undo: false,
    last_feedback_id: null, event_count: 1, learners: ["passthrough"],
    board_hint: null,
    destinations: [
      { key: "taipei", label: "Taipei", country: "Taiwan", region: "Taiwan" },
      { key: "tokyo", label: "Tokyo", country: "Japan", region: "Japan" },
    ],
    needs_destination: false, needs_interests: false, trophies: [], stamp_styles: {}, stamp_art_modes: ["full"],
    themes: THEMES,
    bubble_styles: { b_night_markets: { icon: "moon", color: "#4c3a8a", theme: "nightlife", theme_color: "#4c3a8a" },
      b_museum_days: { icon: "palette", color: "#a21caf", theme: "culture", theme_color: "#7c2d12" },
      b_avoid_tourist_traps: { icon: "compass", color: "#c2410c", theme: "other", theme_color: "#78716c" } },
    ...over,
  };
}

export function makeProof(quest: number, step: number, over: Partial<SubquestProof> = {}): SubquestProof {
  return {
    quest_id: `q${quest}`, step, step_text: `Step ${"ABC"[step] ?? step}${quest}`, quest_title: `Quest ${quest}`, place: `OSM ${quest}`,
    prompt: `Prompt ${"ABC"[step] ?? step}${quest}`, back: `q${quest}-s${step}-back-abc.jpg`, front: `q${quest}-s${step}-front-def.jpg`, taken_at: "2026-11-23T10:00:00+00:00", ...over,
  };
}

/** A trophy as the backend computes it (app/trophies.py): level = tiers reached by value. */
export function makeTrophy(id: string, value: number, over: Partial<Trophy> = {}): Trophy {
  const tiers = over.tiers ?? [1, 5, 15];
  const level = tiers.filter((n) => value >= n).length;
  return {
    id, name: over.name ?? id[0].toUpperCase() + id.slice(1), icon: "trophy", description: `About ${id}.`, unit: "missions", tiers, value, level,
    next_target: level < 3 ? tiers[level] : null,
    earned_at: tiers.map((n, i) => (value >= n ? `2026-11-2${i}T10:00:00+00:00` : null)), ...over,
  };
}
