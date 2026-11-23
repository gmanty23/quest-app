import { Camera, Flame, Map, MessagesSquare, Palette, Star, Trophy as TrophyIcon, Zap, type LucideIcon } from "lucide-react";
import type { Trophy } from "./types";

export const TIER_NAMES = ["Bronze", "Silver", "Gold"] as const;
export const TIER_COLORS = ["#b8743a", "#9aa4ae", "#e2a91a"] as const;

const ICONS: Record<string, LucideIcon> = {
  trophy: TrophyIcon, zap: Zap, camera: Camera, "messages-square": MessagesSquare, map: Map, flame: Flame, palette: Palette, star: Star,
};
export const trophyIcon = (name: string): LucideIcon => ICONS[name] ?? TrophyIcon;

/** "1 mission", "2 missions", "1 day in a row": the unit, singular for one. */
export function unitLabel(unit: string, n: number): string {
  return n === 1 ? unit.replace(/s\b/, "") : unit;
}

/** Progress toward the next tier, 0..1 (1 at gold). */
export function progress(t: Trophy): number {
  if (t.next_target == null) return 1;
  return Math.max(0, Math.min(1, t.value / t.next_target));
}

/** In progress: below gold, closest to the next tier first. Earned: bronze or better, highest tier, then newest. */
export function shelves(list: Trophy[]): { inProgress: Trophy[]; earned: Trophy[] } {
  const inProgress = list.filter((t) => t.level < 3).sort((a, b) => progress(b) - progress(a) || a.name.localeCompare(b.name));
  const latest = (t: Trophy) => t.earned_at.filter(Boolean).sort().at(-1) ?? "";
  const earned = list.filter((t) => t.level > 0).sort((a, b) => b.level - a.level || latest(b).localeCompare(latest(a)));
  return { inProgress, earned };
}

/** One toast line for the tiers reached at once (the toast area shows three at most). */
export function trophyToast(names: string[]): string | null {
  if (names.length === 0) return null;
  return names.length === 1 ? `🏆 New trophy: ${names[0]}` : `🏆 ${names.length} new trophies: ${names.join(", ")}`;
}

/** Tiers newly reached between two snapshots: "Speedrunner · Silver". */
export function newlyEarned(before: Trophy[] | undefined, after: Trophy[]): string[] {
  if (!before) return [];
  const prev = new globalThis.Map(before.map((t) => [t.id, t.level]));
  return after.filter((t) => t.level > (prev.get(t.id) ?? 0)).map((t) => `${t.name} · ${TIER_NAMES[t.level - 1]}`);
}

/** Tiers earned since a moment (the trip's start), for the recap. */
export function earnedSince(list: Trophy[], since: string): { trophy: Trophy; tier: number }[] {
  const t0 = Date.parse(since);
  return list.flatMap((t) => t.earned_at.flatMap((at, i) =>
    at && (!Number.isFinite(t0) || Date.parse(at) >= t0) ? [{ trophy: t, tier: i }] : []));
}
