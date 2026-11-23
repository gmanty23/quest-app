import type { DnaTextResult, StateView } from "./types";

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

/** The active-learning probe strategies (T4) and the control baselines (T2 / T3) read better with what they do. */
const LEARNER_LABELS: Record<string, string> = {
  al_none: "active learning: no exploration",
  al_random: "active learning: random",
  al_entropy: "active learning: uncertainty",
  al_thompson: "active learning: Thompson",
  random: "random (control)",
  static: "static prior (control)",
};

/** A learner's id as people read it: "chain_of_thoughts" -> "chain of thoughts" (ids stay as they are in technical views). */
export function learnerLabel(id: string): string {
  return LEARNER_LABELS[id] ?? id.replace(/_/g, " ");
}

export function cityLabel(city: string): string {
  return city ? city[0].toUpperCase() + city.slice(1) : "";
}

export function fitLabel(p: number | null | undefined): string {
  return p == null ? "No estimate (no learning method selected)" : `Fit estimate ${Math.round(p * 100)}%`;
}

export function kmLabel(km: number | null | undefined, anchorLabel: string | undefined): string | null {
  if (km == null) return null;
  return `${km < 0.1 ? "<0.1" : km.toFixed(1)} km from ${anchorLabel ?? "you"}`;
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

const REGION_ORDER = ["Taiwan", "Japan"]; // DECISIONS #99: Taipei and Tokyo

type Destination = StateView["destinations"][number];

/** Curated destinations grouped by region (Taiwan, Japan, then any other), in the file order inside a group. */
export function groupByRegion(list: Destination[]): [string, Destination[]][] {
  const groups = new Map<string, Destination[]>();
  for (const d of list) groups.set(d.region || "Other", [...(groups.get(d.region || "Other") ?? []), d]);
  const rank = (r: string) => (REGION_ORDER.includes(r) ? REGION_ORDER.indexOf(r) : REGION_ORDER.length);
  return [...groups.entries()].sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0]));
}
