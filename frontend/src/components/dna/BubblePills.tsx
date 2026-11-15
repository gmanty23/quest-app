import { Check, ChevronDown, Info, RotateCcw, X } from "lucide-react";
import { useState } from "react";
import { iconFor, styleFor } from "@/lib/icons";
import type { Bubble, ThemeInfo } from "@/lib/types";

interface Props {
  bubbles: Bubble[];
  themes: ThemeInfo[];
  styles: Record<string, Record<string, string>>;
  isNew: (b: Bubble) => boolean;
  onAction: (id: string, action: "keep" | "restore" | "drop") => void;
  onInfo?: (id: string) => void;
}

const ORDER = { active: 0, suggested: 1, avoided: 2 } as const;

function Pill({ b, color, styles, isNew, onAction, onInfo }: { b: Bubble; color: string } & Pick<Props, "styles" | "isNew" | "onAction" | "onInfo">) {
  const Icon = iconFor(styleFor(styles, b.id).icon);
  const tone = b.status === "avoided" ? "opacity-60" : "";
  return (
    <li className="flex max-w-full flex-col gap-0.5" data-status={b.status}>
      <span
        className={`inline-flex items-center gap-1.5 self-start rounded-full border px-3 py-1.5 text-sm font-medium ${b.status === "suggested" ? "border-dashed" : ""} ${tone}`}
        style={{ borderColor: `color-mix(in oklab, ${color} 55%, transparent)`, background: `color-mix(in oklab, ${color} ${b.status === "suggested" ? 4 : 13}%, white)` }}
        title={b.aliases.length ? `Also known as: ${b.aliases.join(", ")}` : undefined}
      >
        <Icon className="size-3.5" style={{ color }} aria-hidden />
        <span className={b.status === "avoided" ? "line-through" : ""}>{b.name}</span>
        {isNew(b) && <span className="rounded-full bg-primary px-1.5 text-[10px] font-bold uppercase text-primary-foreground">new</span>}
        {onInfo && (
          <button type="button" aria-label={`About ${b.name}`} title="What the app knows about this interest" onClick={() => onInfo(b.id)}><Info className="size-4 opacity-60" aria-hidden /></button>
        )}
        {b.status === "suggested" && (
          <button type="button" aria-label={`Keep ${b.name}`} title="Keep" onClick={() => onAction(b.id, "keep")}><Check className="size-4" aria-hidden /></button>
        )}
        {b.status === "avoided" && (
          <button type="button" aria-label={`Restore ${b.name}`} title="Restore" onClick={() => onAction(b.id, "restore")}><RotateCcw className="size-4" aria-hidden /></button>
        )}
        <button type="button" aria-label={`Drop ${b.name}`} title="Drop from this trip (no negative meaning)" onClick={() => onAction(b.id, "drop")}>
          <X className="size-4" aria-hidden />
        </button>
      </span>
      {b.status === "suggested" && b.because && <span className="pl-3 text-[11px] text-muted-foreground" data-testid="because">{b.because}</span>}
    </li>
  );
}

/** This trip's interests, one coloured section per theme (food, culture, nature, ...). Inside a section: active first, then
 *  suggestions (dashed, with Keep and a "Because you like X" line), then avoided ones. × drops a bubble from THIS trip: it is
 *  forgotten here, it does not mean you dislike it. Nothing ever disappears on its own. */
export function BubblePills({ bubbles, themes, ...rest }: Props) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const known = new Set(themes.map((t) => t.id));
  const by = (id: string) => bubbles.filter((b) => (known.has(b.theme) ? b.theme : "other") === id)
    .sort((a, b) => ORDER[a.status] - ORDER[b.status] || a.name.localeCompare(b.name));
  const suggested = bubbles.filter((b) => b.status === "suggested").length;
  const toggle = (id: string) => setCollapsed((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  return (
    <div className="space-y-4">
      {suggested > 0 && (
        <p className="rounded-2xl bg-primary/10 px-3 py-2 text-xs font-medium text-primary" data-testid="suggestion-count">
          {suggested} suggestion{suggested === 1 ? "" : "s"} to review (✓ keeps one, × drops it from this trip)
        </p>
      )}
      {themes.map((t) => ({ t, bs: by(t.id) })).filter(({ bs }) => bs.length > 0).map(({ t, bs }) => {
        const open = !collapsed.has(t.id);
        return (
          <section key={t.id} aria-label={t.label} data-theme={t.id}>
            <button type="button" aria-expanded={open} onClick={() => toggle(t.id)}
              className="mb-2 flex w-full items-center gap-2 text-left text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              <span className="size-2.5 rounded-full" style={{ background: t.color }} aria-hidden />
              {t.label} <span className="font-normal normal-case tracking-normal">({bs.length})</span>
              <ChevronDown className={`ml-auto size-4 transition-transform ${open ? "" : "-rotate-90"}`} aria-hidden />
            </button>
            {open && <ul className="flex flex-wrap gap-2">{bs.map((b) => <Pill key={b.id} b={b} color={t.color} {...rest} />)}</ul>}
          </section>
        );
      })}
      {bubbles.length === 0 && <p className="text-sm text-muted-foreground">No interests in this trip yet. Tell your guide what you like below.</p>}
    </div>
  );
}
