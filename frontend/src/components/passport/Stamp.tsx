import { useId } from "react";
import { iconFor, styleFor } from "@/lib/icons";
import type { Stamp as StampT } from "@/lib/types";

/** A wax-seal badge drawn in code: icon + colour come from the bubble lookup, text from the quest (motto by the LLM). */
export function Stamp({ stamp, styles, size = "grid" }: { stamp: StampT; styles: Record<string, Record<string, string>>; size?: "grid" | "large" | "small" }) {
  const uid = useId().replace(/:/g, "");
  const style = styleFor(styles, stamp.primary_bubble_id);
  const Icon = iconFor(style.icon);
  const motto = (stamp.badge_motto || stamp.title).split(" ").slice(0, 6).join(" ").toUpperCase();
  const box = size === "large" ? "size-44" : size === "small" ? "size-20" : "size-32";
  // a hand-stamped look: each stamp leans a little, always the same way for the same quest
  const tilt = ([...stamp.quest_id].reduce((n, ch) => n + ch.charCodeAt(0), 0) % 13) - 6;
  return (
    <div className={`relative ${box} shrink-0`} style={{ transform: `rotate(${tilt}deg)` }} role="img" aria-label={`${stamp.title} stamp`} data-testid="stamp">
      <svg viewBox="0 0 200 200" className="absolute inset-0 size-full rounded-full bg-white p-1.5 shadow-soft">
        <defs>
          <path id={`top-${uid}`} d="M 26,100 A 74,74 0 0,1 174,100" />
          <path id={`bot-${uid}`} d="M 20,100 A 80,80 0 0,0 180,100" />
        </defs>
        <circle cx="100" cy="100" r="96" fill="#1f2937" stroke="#b8860b" strokeWidth="3" />
        <circle cx="100" cy="100" r="86" fill="none" stroke="#b8860b" strokeWidth="1" strokeDasharray="3 4" />
        <circle cx="100" cy="100" r="58" fill={style.color} fillOpacity="0.92" stroke="#b8860b" strokeWidth="2" />
        <text fill="#f5d77a" fontSize="12" fontWeight="700" letterSpacing="2.5">
          <textPath href={`#top-${uid}`} startOffset="50%" textAnchor="middle">QUEST COMPLETED</textPath>
        </text>
        <text fill="#f5d77a" fontSize={motto.length > 22 ? 10 : 12} fontWeight="700" letterSpacing="1.5">
          <textPath href={`#bot-${uid}`} startOffset="50%" textAnchor="middle">{motto}</textPath>
        </text>
      </svg>
      <div className="absolute inset-0 grid place-items-center text-white">
        <Icon className={size === "large" ? "size-14" : size === "small" ? "size-6" : "size-10"} aria-hidden />
      </div>
    </div>
  );
}
