export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

/** A learner's id as people read it: "chain_of_thoughts" -> "chain of thoughts" (ids stay as they are in technical views). */
export function learnerLabel(id: string): string {
  return id.replace(/_/g, " ");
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
