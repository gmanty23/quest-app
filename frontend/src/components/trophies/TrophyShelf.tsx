import { Check } from "lucide-react";
import { useState } from "react";
import { Sheet } from "@/components/ui/sheet";
import { shelves, TIER_COLORS, TIER_NAMES, unitLabel } from "@/lib/trophies";
import type { Trophy } from "@/lib/types";
import { TrophyBadge } from "./TrophyBadge";

/** Passport's Trophies (YouVersion-style badges, DECISIONS #111): what you are working on, and what you have earned. */
export function TrophyShelf({ trophies }: { trophies: Trophy[] }) {
  const [open, setOpen] = useState<Trophy | null>(null);
  const { inProgress, earned } = shelves(trophies);
  const row = (list: Trophy[], show: "earned" | "next", label: string) => (
    <ul aria-label={label} className="scrollbar-hide flex gap-3 overflow-x-auto px-6 pb-3 pt-1">
      {list.map((t) => (
        <li key={t.id} className="w-24 shrink-0">
          <button type="button" onClick={() => setOpen(t)} className="flex w-full flex-col items-center gap-1.5 text-center"
            aria-label={`${t.name}: ${show === "earned" ? TIER_NAMES[t.level - 1] : `${t.value} of ${t.next_target}`}`}>
            <TrophyBadge trophy={t} show={show} />
            <span className="mt-1 font-display text-xs font-bold leading-tight">{t.name}</span>
            {show === "next" && <span className="text-[11px] tabular-nums text-muted-foreground">{t.value}/{t.next_target}</span>}
          </button>
        </li>
      ))}
    </ul>
  );
  return (
    <section aria-label="Trophies" className="mb-4">
      <p className="mx-6 mb-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">In progress</p>
      {inProgress.length ? row(inProgress, "next", "In progress") : (
        <p className="mx-6 mb-3 text-sm text-muted-foreground">Every trophy is gold. Legend.</p>
      )}
      <p className="mx-6 mb-1 mt-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Earned</p>
      {earned.length ? row(earned, "earned", "Earned") : (
        <p className="mx-6 mb-3 rounded-2xl border-2 border-dashed border-foreground/30 px-4 py-3 text-sm text-muted-foreground" data-testid="no-trophies">
          No trophies yet. Complete a mission to earn your first one.
        </p>
      )}
      <Sheet open={open != null} onOpenChange={(o) => !o && setOpen(null)} title={open?.name ?? "Trophy"} description={open?.description} variant="center">
        {open && (
          <div className="flex flex-col items-center gap-4">
            <TrophyBadge trophy={open} show={open.level > 0 ? "earned" : "next"} size="lg" />
            <p className="font-display text-lg font-bold">{open.value} {unitLabel(open.unit, open.value)}</p>
            <ol className="w-full space-y-2" aria-label="Levels">
              {open.tiers.map((need, i) => {
                const at = open.earned_at[i];
                return (
                  <li key={i} className="flex items-center gap-3 rounded-2xl border-2 border-foreground/80 bg-card px-3 py-2">
                    <span className="grid size-7 place-items-center rounded-full border-2 border-foreground text-xs font-bold"
                      style={{ background: at ? TIER_COLORS[i] : "transparent" }}>{at ? <Check className="size-4 text-white" aria-hidden /> : i + 1}</span>
                    <span className="flex-1 text-sm"><strong>{TIER_NAMES[i]}</strong> · {need} {unitLabel(open.unit, need)}</span>
                    <span className="text-xs text-muted-foreground">
                      {at ? new Date(at).toLocaleDateString() : `${Math.max(0, need - open.value)} to go`}
                    </span>
                  </li>
                );
              })}
            </ol>
          </div>
        )}
      </Sheet>
    </section>
  );
}
