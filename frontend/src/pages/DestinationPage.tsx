import { MapPin } from "lucide-react";
import { useState } from "react";
import { CitySearch } from "@/components/CitySearch";
import { groupByRegion } from "@/lib/format";
import { useSettings } from "@/lib/queries";
import type { StateView } from "@/lib/types";
import { ErrorBox } from "./QuestsPage";
/** First run: "Where are you travelling?" a city prepared by hand, or any other one with the search. Also used to change city. */
export function DestinationPage({ state, onChosen }: { state: StateView; onChosen?: () => void }) {
  const settings = useSettings();
  const [error, setError] = useState<string | null>(null);
  const choose = (city: string) => settings.mutate({ city }, { onSuccess: () => onChosen?.(), onError: (e) => setError(e.message) });
  return (
    <div className="mx-auto flex h-dvh max-w-md flex-col bg-background">
      <main className="scrollbar-hide flex-1 space-y-6 overflow-y-auto px-6 pb-10 pt-10">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">Quest Companion</p>
          <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight">Where are you travelling?</h1>
          <p className="mt-2 text-sm text-muted-foreground">Pick a city. Your guide writes short quests there and learns what you like as you go.</p>
        </div>
        {error && <ErrorBox message={error} />}
        {groupByRegion(state.destinations).map(([region, cities]) => (
          <section key={region} aria-label={region}>
            <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{region}</h2>
            <div className="grid grid-cols-2 gap-3">
              {cities.map((c) => (
                <button key={c.key} type="button" disabled={settings.isPending}
                  onClick={() => choose(c.key)}
                  className="flex flex-col items-start gap-1 rounded-2xl border border-border bg-card p-4 text-left transition hover:border-primary/50 hover:bg-primary/5 disabled:opacity-60">
                  <span className="flex items-center gap-1.5 text-base font-semibold"><MapPin className="size-4 text-primary" aria-hidden />{c.label}</span>
                  <span className="text-xs text-muted-foreground">{c.country}</span>
                </button>
              ))}
            </div>
          </section>
        ))}
        <section aria-label="Any other city">
          <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Any other city</h2>
          <CitySearch onPick={choose} disabled={settings.isPending} />
        </section>
      </main>
    </div>
  );
}
