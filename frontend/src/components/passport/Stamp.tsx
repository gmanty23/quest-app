import { useId } from "react";
import { photoUrl } from "@/lib/api";
import { iconFor, styleFor } from "@/lib/icons";
import type { Stamp as StampT, TripStampStyle } from "@/lib/types";

type Size = "grid" | "large" | "small";
const BOX: Record<Size, string> = { large: "size-44", small: "size-20", grid: "size-32" };
const GOLD = "#b8860b";

interface Props {
  stamp: StampT;
  styles: Record<string, Record<string, string>>;
  size?: Size;
  tripStyle?: TripStampStyle;
  /** the AI picture is on its way: the seal shows a soft pulse meanwhile */
  drawing?: boolean;
}

/** A passport stamp (DECISIONS #126, #131): the whole stamp drawn by the AI in the trip's style (`art.full`), or the
 * code-drawn wax seal while it is being drawn, when AI pictures are off, or when drawing failed. */
export function Stamp({ stamp, styles, size = "grid", tripStyle, drawing = false }: Props) {
  // a hand-stamped look: each stamp leans a little, always the same way for the same quest
  const tilt = ([...stamp.quest_id].reduce((n, ch) => n + ch.charCodeAt(0), 0) % 13) - 6;
  const full = (stamp.art ?? {}).full;
  const trip = stamp.trip_id || tripStyle?.trip_id || "";
  if (full && trip) {
    return (
      <div className={`relative ${BOX[size]} shrink-0`} style={{ transform: `rotate(${tilt}deg)` }} role="img"
        aria-label={`${stamp.title} stamp`} data-testid="stamp" data-look="full">
        <img src={photoUrl(trip, full)} alt="" className="size-full object-contain mix-blend-multiply dark:mix-blend-normal" />
      </div>
    );
  }
  return <WaxSeal stamp={stamp} styles={styles} size={size} tilt={tilt} drawing={drawing} />;
}

/** The wax-seal badge drawn in code: "QUEST COMPLETED" and the motto (by the LLM) in gold around the interest's
 * colour + icon. */
function WaxSeal({ stamp, styles, size, tilt, drawing }: {
  stamp: StampT; styles: Props["styles"]; size: Size; tilt: number; drawing: boolean;
}) {
  const uid = useId().replace(/:/g, "");
  const style = styleFor(styles, stamp.primary_bubble_id);
  const Icon = iconFor(style.icon);
  const motto = (stamp.badge_motto || stamp.title).split(" ").slice(0, 6).join(" ").toUpperCase();
  return (
    <div className={`relative ${BOX[size]} shrink-0`} style={{ transform: `rotate(${tilt}deg)` }} role="img"
      aria-label={`${stamp.title} stamp`} data-testid="stamp" data-look="classic">
      <svg viewBox="0 0 200 200" className="absolute inset-0 size-full rounded-full bg-white p-1.5 shadow-soft">
        <defs>
          <path id={`top-${uid}`} d="M 26,100 A 74,74 0 0,1 174,100" />
          <path id={`bot-${uid}`} d="M 20,100 A 80,80 0 0,0 180,100" />
        </defs>
        <circle cx="100" cy="100" r="96" fill="#1f2937" stroke={GOLD} strokeWidth="3" />
        <circle cx="100" cy="100" r="86" fill="none" stroke={GOLD} strokeWidth="1" strokeDasharray="3 4" />
        <circle cx="100" cy="100" r="58" fill={style.color} fillOpacity="0.92" stroke={GOLD} strokeWidth="2" />
        <text fill="#f5d77a" fontSize="12" fontWeight="700" letterSpacing="2.5">
          <textPath href={`#top-${uid}`} startOffset="50%" textAnchor="middle">QUEST COMPLETED</textPath>
        </text>
        <text fill="#f5d77a" fontSize={motto.length > 22 ? 10 : 12} fontWeight="700" letterSpacing="1.5">
          <textPath href={`#bot-${uid}`} startOffset="50%" textAnchor="middle">{motto}</textPath>
        </text>
      </svg>
      <div className={`absolute inset-0 grid place-items-center text-white ${drawing ? "animate-pulse" : ""}`}
        data-testid={drawing ? "stamp-drawing" : undefined}>
        <Icon className={size === "large" ? "size-14" : size === "small" ? "size-6" : "size-10"} aria-hidden />
      </div>
    </div>
  );
}
