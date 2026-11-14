import { Check, RotateCcw, X } from "lucide-react";
import { iconFor, styleFor } from "@/lib/icons";
import type { Bubble, Trip } from "@/lib/types";

interface Props {
  bubbles: Bubble[];
  trip: Trip;
  styles: Record<string, Record<string, string>>;
  isNew: (b: Bubble) => boolean;
  onAction: (id: string, action: "keep" | "restore" | "mute" | "unmute") => void;
}

function Pill({ b, trip, styles, isNew, onAction }: { b: Bubble } & Omit<Props, "bubbles">) {
  const Icon = iconFor(styleFor(styles, b.id).icon);
  const muted = !trip.enabled_bubble_ids.includes(b.id);
  const base = "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium";
  const tone =
    b.status === "avoided" ? "border-border bg-muted text-muted-foreground"
    : b.status === "suggested" ? "border-dashed border-primary/50 bg-card text-primary"
    : muted ? "border-border bg-muted text-muted-foreground line-through"
    : "border-primary/25 bg-primary/10 text-primary";
  return (
    <li className={`${base} ${tone}`} data-status={b.status} data-muted={muted}>
      <Icon className="size-3.5" aria-hidden />
      <span>{b.name}</span>
      {isNew(b) && <span className="rounded-full bg-primary px-1.5 text-[10px] font-bold uppercase text-primary-foreground">new</span>}
      {b.status === "suggested" && (
        <button type="button" aria-label={`Keep ${b.name}`} title="Keep" onClick={() => onAction(b.id, "keep")}><Check className="size-4" aria-hidden /></button>
      )}
      {b.status === "avoided" && (
        <button type="button" aria-label={`Restore ${b.name}`} title="Restore" onClick={() => onAction(b.id, "restore")}><RotateCcw className="size-4" aria-hidden /></button>
      )}
      {b.status !== "avoided" && (muted ? (
        <button type="button" aria-label={`Unmute ${b.name}`} title="Unmute for this trip" onClick={() => onAction(b.id, "unmute")}><RotateCcw className="size-4" aria-hidden /></button>
      ) : (
        <button type="button" aria-label={`Mute ${b.name}`} title="Mute for this trip" onClick={() => onAction(b.id, "mute")}><X className="size-4" aria-hidden /></button>
      ))}
    </li>
  );
}

/** Interest bubbles by status: active, suggested (Keep), avoided (Restore). × mutes for this trip only. */
export function BubblePills({ bubbles, ...rest }: Props) {
  const groups: [string, Bubble[]][] = [
    ["Active loadout", bubbles.filter((b) => b.status === "active")],
    ["Suggested for you", bubbles.filter((b) => b.status === "suggested")],
    ["Avoided", bubbles.filter((b) => b.status === "avoided")],
  ];
  return (
    <div className="space-y-4">
      {groups.filter(([, bs]) => bs.length > 0).map(([label, bs]) => (
        <section key={label} aria-label={label}>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{label}</p>
          <ul className="flex flex-wrap gap-2">{bs.map((b) => <Pill key={b.id} b={b} {...rest} />)}</ul>
        </section>
      ))}
    </div>
  );
}
