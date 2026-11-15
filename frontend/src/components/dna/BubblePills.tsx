import { Check, RotateCcw, X } from "lucide-react";
import { iconFor, styleFor } from "@/lib/icons";
import type { Bubble } from "@/lib/types";

interface Props {
  bubbles: Bubble[];
  styles: Record<string, Record<string, string>>;
  isNew: (b: Bubble) => boolean;
  onAction: (id: string, action: "keep" | "restore" | "drop") => void;
}

function Pill({ b, styles, isNew, onAction }: { b: Bubble } & Omit<Props, "bubbles">) {
  const Icon = iconFor(styleFor(styles, b.id).icon);
  const base = "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium";
  const tone =
    b.status === "avoided" ? "border-border bg-muted text-muted-foreground"
    : b.status === "suggested" ? "border-dashed border-primary/50 bg-card text-primary"
    : "border-primary/25 bg-primary/10 text-primary";
  return (
    <li className={`${base} ${tone}`} data-status={b.status}>
      <Icon className="size-3.5" aria-hidden />
      <span>{b.name}</span>
      {isNew(b) && <span className="rounded-full bg-primary px-1.5 text-[10px] font-bold uppercase text-primary-foreground">new</span>}
      {b.status === "suggested" && (
        <button type="button" aria-label={`Keep ${b.name}`} title="Keep" onClick={() => onAction(b.id, "keep")}><Check className="size-4" aria-hidden /></button>
      )}
      {b.status === "avoided" && (
        <button type="button" aria-label={`Restore ${b.name}`} title="Restore" onClick={() => onAction(b.id, "restore")}><RotateCcw className="size-4" aria-hidden /></button>
      )}
      <button type="button" aria-label={`Drop ${b.name}`} title="Drop from this trip (no negative meaning)" onClick={() => onAction(b.id, "drop")}>
        <X className="size-4" aria-hidden />
      </button>
    </li>
  );
}

/** This trip's interest bubbles by status: active, suggested (Keep), avoided (Restore). × drops a bubble from THIS trip:
 *  it is forgotten here, it does not mean you dislike it. Nothing ever disappears on its own. */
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
      {bubbles.length === 0 && <p className="text-sm text-muted-foreground">No interests in this trip yet. Tell your guide what you like below.</p>}
    </div>
  );
}
