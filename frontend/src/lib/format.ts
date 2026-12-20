import type { DnaTextResult, StateView } from "./types";

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

/** The active-learning probe strategies and the controls read better with what they do. */
const LEARNER_LABELS: Record<string, string> = {
  passthrough: "no learning (control)",
  al_none: "active learning: no exploration",
  al_random: "active learning: random",
  al_entropy: "active learning: uncertainty",
  al_thompson: "active learning: Thompson",
  random: "random (control)",
  static: "static prior (control)",
  bandit_pairs: "bandit with pair likings",
  fusion: "fusion (bandit + AI)",
  llm_direct: "direct prompting (ChatGPT-style)",
  llm_direct_flash: "direct prompting, flash model",
};

/** A learner's id as people read it: "chain_of_thoughts" -> "chain of thoughts" (ids stay as they are in technical views). */
export function learnerLabel(id: string): string {
  return LEARNER_LABELS[id] ?? id.replace(/_/g, " ");
}

const CITY_LABELS = new Map<string, string>();

/** The names behind the city keys ("valencia_es_344953" -> "Valencia"), kept from every state the server sends. */
export function rememberCities(list: { key: string; label: string }[] | undefined): void {
  for (const d of Array.isArray(list) ? list : []) CITY_LABELS.set(d.key, d.label);
}

export function cityLabel(city: string): string {
  return CITY_LABELS.get(city) ?? (city ? city[0].toUpperCase() + city.slice(1) : "");
}

export function fitLabel(p: number | null | undefined): string {
  return p == null ? "No estimate for this quest" : `Fit estimate ${Math.round(p * 100)}%`;
}

export function kmLabel(km: number | null | undefined, anchorLabel: string | undefined, approx = false): string | null {
  if (km == null) return null;
  return `${approx ? "≈ " : ""}${km < 0.1 ? "<0.1" : km.toFixed(1)} km from ${anchorLabel ?? "you"}`;
}

export function safeStorage() {
  try {
    const k = "__quest_probe__";
    window.localStorage.setItem(k, "1");
    window.localStorage.removeItem(k);
    return window.localStorage;
  } catch {
    return null;
  }
}

/** The toast line for a /dna/text result ("Added: … · Updated: …"), or a hint when nothing was found. */
export function summarize(r: DnaTextResult): string {
  const parts = [
    r.added.length ? `Added: ${r.added.join(", ")}` : "",
    r.merged.length ? `Updated: ${r.merged.join(", ")}` : "",
    r.avoided.length ? `Avoiding: ${r.avoided.join(", ")}` : "",
  ].filter(Boolean);
  return parts.join(" · ") || "Nothing new found in that text.";
}

const REGION_ORDER = ["Taiwan", "Japan"]; // Taipei and Tokyo first; "Your cities" = added with the search

type Destination = StateView["destinations"][number];

/** Curated destinations grouped by region (Taiwan, Japan, then any other), in the file order inside a group. */
export function groupByRegion(list: Destination[]): [string, Destination[]][] {
  const groups = new Map<string, Destination[]>();
  for (const d of list) groups.set(d.region || "Other", [...(groups.get(d.region || "Other") ?? []), d]);
  const rank = (r: string) => (REGION_ORDER.includes(r) ? REGION_ORDER.indexOf(r) : REGION_ORDER.length);
  return [...groups.entries()].sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0]));
}

/** "45 min", "1 h 05" from minutes. */
export function minutesLabel(min: number): string {
  const m = Math.max(0, Math.round(min));
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`;
}

/** The code-made time estimate: "≈ 45–60 min", or null when there is none. */
export function estimateLabel(lo: number | null | undefined, hi: number | null | undefined): string | null {
  if (lo == null) return null;
  if (hi == null || hi <= lo) return `≈ ${minutesLabel(lo)}`;
  return lo < 60 && hi <= 60 ? `≈ ${lo}–${hi} min` : `≈ ${minutesLabel(lo)}–${minutesLabel(hi)}`;
}

/** A running timer: "0:42:10" (h:mm:ss); negative time reads as 0. */
export function formatElapsed(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
}

/** How long a mission took ("Done in 1 h 05"), from two ISO times; null when one is missing or unreadable. */
export function doneIn(started: string | null | undefined, completed: string | null | undefined): string | null {
  if (!started || !completed) return null;
  const ms = Date.parse(completed) - Date.parse(started);
  if (!Number.isFinite(ms) || ms < 0) return null;
  return `Done in ${minutesLabel(Math.max(1, ms / 60000))}`;
}
