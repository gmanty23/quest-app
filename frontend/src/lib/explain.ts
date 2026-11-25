/** Plain-language helpers for Developer Mode and the "Why?" sheets. They only RE-WORD numbers the backend already has. */
import { learnerLabel } from "./format";
import type { Bubble, Card, Trip } from "./types";

export const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

/** θ in [-2, 2] as words. */
export function likingWords(theta: number): string {
  if (theta >= 1.2) return "Loves it";
  if (theta >= 0.5) return "Likes it";
  if (theta >= 0.15) return "Leaning yes";
  if (theta > -0.15) return "Not sure yet";
  if (theta > -0.5) return "Leaning no";
  return "Avoids it";
}

/** σ(θ) as a whole percent: the model's fit estimate for this interest (not a calibrated probability). */
export const likingPercent = (theta: number) => Math.round(sigmoid(theta) * 100);

/** Position of θ on a bar from -2 (left) to +2 (right), 0..100. */
export const likingPosition = (theta: number) => Math.max(0, Math.min(100, ((theta + 2) / 4) * 100));

/** v (evidence) → 0..5 filled dots. v = 1 is "no evidence yet" (0 dots); more evidence fills the meter (1 - 1/√v). */
export function confidenceDots(v: number): number {
  if (!(v > 0)) return 0;
  return Math.max(0, Math.min(5, Math.round(5 * (1 - 1 / Math.sqrt(v)))));
}

export function confidenceWords(dots: number): string {
  if (dots <= 0) return "No evidence yet";
  if (dots <= 2) return "Low confidence";
  if (dots === 3) return "Medium confidence";
  return "High confidence";
}

export const SOURCE_WORDS: Record<string, string> = {
  landmark: "the built-in landmark list",
  nominatim: "an OpenStreetMap search (Nominatim)",
  photon: "an OpenStreetMap search (Photon)",
  cache: "an earlier saved lookup",
  approximate: "its neighbourhood (the exact place was not on the map)",
  "name variant": "a simpler spelling of the name",
};

/** "photon, name variant" -> "an OpenStreetMap search (Photon), a simpler spelling of the name" (DECISIONS #132). */
export function sourceLabel(source: unknown): string {
  return String(source).split(", ").map((p) => SOURCE_WORDS[p] ?? p).join(", ");
}

export const STATUS_WORDS: Record<string, string> = { active: "Active", suggested: "Suggested", avoided: "Avoided" };

export const ORIGIN_WORDS: Record<string, string> = {
  user_explicit: "you typed it",
  ai_inferred: "the guide suggested it",
  wildcard_probe: "a new idea the guide is testing",
};

export const GLOSSARY: { term: string; plain: string }[] = [
  { term: "Liking (θ)", plain: "How much the app thinks you like this interest, from −2 (avoid) to +2 (love). It moves when you Keep, Restore, type or drop an interest, and, with a learning method such as the bandit, after every answer that says something about your taste." },
  { term: "Fit estimate (σ(θ))", plain: "The same number as a percentage. It is an estimate, not a calibrated probability." },
  { term: "Confidence (v)", plain: "How much evidence backs the liking. It starts empty; a learning method fills it as you accept, decline and rate quests." },
  { term: "Declines in a row (d)", plain: "How many times in a row you said 'not interested' to a quest built only on this interest. A learner can use it to stop suggesting it." },
  { term: "Sent to the AI", plain: "This interest was in the last request the app made to the quest-writing AI (3 favourites + 2 to test; the 6th card, “Something new”, tests an idea that is not one of your interests yet)." },
  { term: "Something new (wildcard)", plain: "One card per board tests a brand-new idea. Accepting it, or saying you're not interested, saves it as a suggested interest; a declined one is not tested again for now." },
];

// ---- "Why this quest?" and interest info (user-facing transparency) --------------------------------------------------

export interface Check {
  ok: boolean;
  text: string;
}
export interface WhyQuest {
  role: string;
  interests: string[];
  checks: Check[];
  estimate: string;
}

const LEVELS: Record<number, string> = { 1: "Observer", 2: "Explorer", 3: "Connector" };
const TIRED_LIMIT_KM = 1.0;

/** "How far will you go?" (DECISIONS #82, #103). Distances mirror backend config.MOBILITY_KM. */
export type Mobility = "neighbourhood" | "nearby" | "city" | "region";
export const MOBILITY_LEVELS: { id: Mobility; label: string; km: number | null; hint: string }[] = [
  { id: "neighbourhood", label: "My neighbourhood", km: 2, hint: "Quests within about 2 km, walkable." },
  { id: "nearby", label: "Nearby areas", km: 5, hint: "Quests within about 5 km: nearby districts, a short metro or bus ride." },
  { id: "city", label: "Anywhere in the city", km: null, hint: "Quests anywhere in the city." },
  { id: "region", label: "Day trip", km: 40, hint: "Quests up to about 40 km away, nearby towns included." },
];
export const mobilityLevel = (m: string | undefined) =>
  MOBILITY_LEVELS.find((l) => l.id === (m === "street" ? "neighbourhood" : m)) ?? MOBILITY_LEVELS.find((l) => l.id === "city")!;

/** Everything the app can honestly say about why one card is on the board. Only re-words stored facts. */
export function whyThisQuest(card: Card, trip: Trip, names: Record<string, string>, audit: Record<string, unknown> | undefined, learner: string): WhyQuest {
  const c = card.candidate;
  const kinds = new Set(trip.session_constraints.map((x) => x.kind));
  const social = c.social_level ?? 2;
  const checks: Check[] = [];
  checks.push({ ok: social <= trip.social_battery, text: `Fits your social battery (needs level ${social} ${LEVELS[social] ?? ""}, you chose ${trip.social_battery} ${LEVELS[trip.social_battery] ?? ""})`.replace(" ,", ",").replace(" )", ")") });
  if (kinds.has("raining")) checks.push({ ok: !!c.indoor, text: c.indoor ? "Indoor, so fine while it's raining" : "Outdoor, but raining is switched on" });
  else checks.push({ ok: true, text: c.indoor ? "An indoor quest" : "An outdoor quest" });
  if (kinds.has("budget_only")) checks.push({ ok: c.cost_tier === "free" || c.cost_tier === "budget", text: `Within your budget-only day (cost level: ${c.cost_tier})` });
  if (c.place_approx) checks.push({ ok: true, text: `Approximate location: the map could not find “${c.place_query}”, so it is placed at its neighbourhood${c.neighborhood ? ` (${c.neighborhood})` : ""}` });
  else checks.push({ ok: true, text: c.osm_name ? `A real place on the map: ${c.osm_name}${audit?.source ? ` (found via ${sourceLabel(audit.source)})` : ""}` : `Place: ${c.place_query}` });
  if (c.distance_km != null) {
    const tired = kinds.has("tired") || kinds.has("too_far");
    const level = mobilityLevel(trip.mobility);
    const km = tired && (level.km == null || level.km > TIRED_LIMIT_KM) ? TIRED_LIMIT_KM : level.km;
    const why = km == null ? "" : km === TIRED_LIMIT_KM && tired
      ? ` (within the ${TIRED_LIMIT_KM.toFixed(1)} km limit for a tired / too-far day)`
      : `, within your “${level.label}” range`;
    checks.push({ ok: km == null || c.distance_km <= km, text: `${c.distance_km < 0.1 ? "<0.1" : c.distance_km.toFixed(1)} km from ${trip.anchor?.label ?? "you"}${why}` });
  } else {
    checks.push({ ok: false, text: "Distance not checked: tell the app where you are with “I'm near…”" });
  }
  checks.push({ ok: true, text: "A place you haven't seen on a board before" });

  const role = card.role === "exploit"
    ? "A safe bet: it is built from interests you told the guide about."
    : card.role === "wildcard"
      ? `Something new: a test of an idea you have never mentioned (“${c.new_tag ?? "a new interest"}”). If you accept it, or say you're not interested, it is saved as a suggested interest so the guide remembers your answer. It is the same for every learning method.`
      : "A test: it explores something the guide is not sure you like yet, so your answer teaches it something.";
  const estimate = card.p == null
    ? `No fit estimate yet: the “${learnerLabel(learner)}” learner ${learner === "passthrough" ? "is a placeholder that does not predict anything. A learning method will fill this in" : "gave no estimate for this quest"}.`
    : `The “${learnerLabel(learner)}” learner estimates a ${Math.round(card.p * 100)}% fit. It is an estimate, not a calibrated probability.`;
  const interests = card.role === "wildcard" && c.new_tag
    ? [`${c.new_tag} (new)`]
    : c.bubble_ids.map((id) => {
      const name = names[id] ?? id.replace(/^b_/, "").replace(/_/g, " ");
      return (c.inferred_bubble_ids ?? []).includes(id) ? `${name} (matched from the quest's text)` : name;
    });
  if (card.role === "wildcard") checks.push({ ok: true, text: "A new idea: not one of your interests, not one you avoid or removed" });
  return { role, interests, checks, estimate };
}

/** Plain sentences about one interest bubble. */
export function aboutBubble(b: Bubble, opts: { sent: boolean; names: Record<string, string>; themeLabel?: string }): string[] {
  const out: string[] = [];
  out.push(b.origin === "user_explicit" ? "You told the guide about this interest."
    : b.origin === "wildcard_probe" ? "It came from a “Something new” card you answered."
    : "The guide suggested this interest.");
  if (b.probe_hold) out.push("You said you weren't interested, so the guide keeps it as a note and won't test it again for now.");
  if (b.because) out.push(b.because + ".");
  if (b.status === "suggested") out.push("It is only a suggestion: press ✓ to keep it, or × to drop it.");
  if (b.status === "avoided") out.push("The guide will not write quests about this. Restore it to undo that.");
  out.push(`Liking: ${likingWords(b.theta).toLowerCase()} (${likingPercent(b.theta)}% fit estimate).`);
  out.push(`${confidenceWords(confidenceDots(b.v))}${confidenceDots(b.v) === 0 ? ": no learning method has adjusted it yet" : ""}.`);
  out.push(opts.sent ? "It was part of the last request to the quest-writing AI." : "It was not part of the last request to the quest-writing AI.");
  if (b.aliases.length) out.push(`Also called: ${b.aliases.join(", ")}.`);
  const rel = b.related_to.map((id) => opts.names[id]).filter(Boolean);
  if (rel.length && !b.because) out.push(`Related to: ${rel.join(", ")}.`);
  if (opts.themeLabel) out.push(`Shown under “${opts.themeLabel}”: only to keep the screen tidy.`);
  return out;
}
