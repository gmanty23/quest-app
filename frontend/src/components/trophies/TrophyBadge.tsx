import { createElement } from "react";
import { cn } from "@/lib/utils";
import { progress, TIER_COLORS, TIER_NAMES, trophyIcon } from "@/lib/trophies";
import type { Trophy } from "@/lib/types";

interface Props {
  trophy: Trophy;
  /** which tier to show: the earned level (shelf "Earned") or the one being worked on (shelf "In progress") */
  show?: "earned" | "next";
  size?: "md" | "lg";
  className?: string;
}

/** A medal drawn in code (DECISIONS #111): tier ring, icon, and a progress ring toward the next tier. Locked = grey. */
export function TrophyBadge({ trophy: t, show = "next", size = "md", className }: Props) {
  const tier = show === "earned" ? t.level - 1 : Math.min(t.level, 2); // 0..2
  const lit = show === "earned" || t.level > tier;
  const color = lit ? TIER_COLORS[tier] : "var(--color-muted-foreground)";
  const frac = show === "earned" ? 1 : progress(t);
  const R = 46, C = 2 * Math.PI * R;
  const px = size === "lg" ? "size-32" : "size-20";
  return (
    <div className={cn("relative shrink-0", px, className)} role="img"
      aria-label={`${t.name}, ${show === "earned" ? TIER_NAMES[tier] : t.next_target != null ? `${t.value} of ${t.next_target} ${t.unit}` : "Gold"}`}>
      <svg viewBox="0 0 100 100" className="absolute inset-0 size-full -rotate-90">
        <circle cx="50" cy="50" r={R} fill="none" stroke="var(--color-border)" strokeWidth="6" />
        <circle cx="50" cy="50" r={R} fill="none" stroke={TIER_COLORS[tier]} strokeWidth="6" strokeLinecap="round"
          strokeDasharray={`${C * frac} ${C}`} data-testid="progress-ring" />
      </svg>
      <div className={cn("absolute inset-[14%] grid place-items-center rounded-full border-2 border-foreground shadow-sticker-sm",
        !lit && "opacity-60")} style={{ background: lit ? color : "var(--color-muted)" }}>
        {createElement(trophyIcon(t.icon), { className: cn(size === "lg" ? "size-11" : "size-7", lit ? "text-white drop-shadow" : "text-muted-foreground"), "aria-hidden": true })}
      </div>
      {show === "earned" && (
        <span className="absolute -bottom-1 left-1/2 -translate-x-1/2 -rotate-3 rounded-sm border border-foreground px-1.5 text-[9px] font-bold uppercase tracking-wider text-foreground"
          style={{ background: TIER_COLORS[tier] }}>{TIER_NAMES[tier]}</span>
      )}
    </div>
  );
}
