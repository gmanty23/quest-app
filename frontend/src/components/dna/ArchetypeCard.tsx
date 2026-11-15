import { RefreshCw, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Trip } from "@/lib/types";

/** The AI-written Traveler Archetype of THIS trip (saved with it as a memory). It only changes when YOU press Refresh (never in the background). */
export function ArchetypeCard({ trip, busy, onRefresh }: { trip: Trip; busy?: boolean; onRefresh: () => void }) {
  const a = trip.archetype;
  return (
    <section className="glass shadow-soft rounded-3xl border border-border/60 p-5" aria-label="Your archetype">
      <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-primary">
        <Sparkles className="size-4" aria-hidden /> Your archetype
      </p>
      {a ? (
        <>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight">{a.title}</h2>
          <p className="mt-1 text-muted-foreground">{a.bio}</p>
        </>
      ) : (
        <p className="mt-2 text-muted-foreground">No archetype yet. Ask your guide to write one from your interests.</p>
      )}
      {trip.archetype_needs_refresh && a && (
        <p className="mt-3 rounded-2xl bg-primary/10 px-3 py-2 text-xs text-primary" role="status">Your top interests changed. Refresh to update it.</p>
      )}
      <Button variant="outline" className="mt-4 rounded-2xl border-primary/25 text-primary" disabled={busy} onClick={onRefresh}>
        <RefreshCw className={busy ? "animate-spin" : ""} aria-hidden /> {a ? "Refresh archetype" : "Create archetype"}
      </Button>
    </section>
  );
}
