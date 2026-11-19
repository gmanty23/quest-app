import { useState } from "react";
import { InterestInput } from "@/components/dna/InterestInput";
import { cityLabel, summarize } from "@/lib/format";
import type { StateView } from "@/lib/types";

/** First run, after the destination (decision #97): "What are you into?", asked once. Later edits happen in Trip DNA. */
export function InterestsStep({ state, onChangeCity }: { state: StateView; onChangeCity: () => void }) {
  const [note, setNote] = useState<string | null>(null);
  const city = state.destinations.find((d) => d.key === state.trip.city)?.label ?? cityLabel(state.trip.city);
  return (
    <div className="mx-auto flex h-dvh max-w-md flex-col bg-background">
      <main className="scrollbar-hide flex-1 space-y-5 overflow-y-auto px-6 pb-10 pt-10">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">
            Trip to {city} · <button type="button" onClick={onChangeCity} className="underline underline-offset-2">change</button>
          </p>
          <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight">What are you into?</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Tell your guide a few things you enjoy, or want to avoid: “night markets, temples, no crowded malls”. You only do
            this once; you can change it any time in Trip DNA.
          </p>
        </div>
        <InterestInput submitLabel="Start exploring"
          onResult={(r) => setNote(r.added.length || r.merged.length || r.avoided.length ? null : summarize(r))}
          onError={(e) => setNote(e.message)} />
        {note && <p className="text-sm text-muted-foreground" role="status">{note}</p>}
      </main>
    </div>
  );
}
