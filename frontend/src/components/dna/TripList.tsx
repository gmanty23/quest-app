import { ChevronDown, ChevronRight, Plus } from "lucide-react";
import { useState } from "react";
import { CitySearch } from "@/components/CitySearch";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { cityLabel } from "@/lib/format";
import type { StateView } from "@/lib/types";

interface Props {
  state: StateView;
  onSwitch: (trip_id: string) => void;
  onCreate: (name: string, city: string) => void;
}

/** Create New Trip (city + name) and Past Trip Loadouts (Load switches the active trip). */
export function TripList({ state, onSwitch, onCreate }: Props) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [city, setCity] = useState(state.trip.city);
  const [added, setAdded] = useState<{ key: string; label: string } | null>(null);  // a city just found with the search
  const [searching, setSearching] = useState(false);
  const [peek, setPeek] = useState<string | null>(null);  // the trip whose saved interests are shown
  const others = state.trips.filter((t) => t.trip_id !== state.trip.trip_id);
  return (
    <>
      <Button className="h-12 w-full rounded-2xl text-base" onClick={() => { setCity(state.trip.city); setName(""); setSearching(false); setOpen(true); }}><Plus aria-hidden /> Create New Trip</Button>
      {others.length > 0 && (
        <section className="mt-6" aria-label="Past trip loadouts">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Past trip loadouts</p>
          <ul className="space-y-2">
            {others.map((t) => (
              <li key={t.trip_id} className="glass rounded-2xl border border-border/60">
                <button type="button" onClick={() => onSwitch(t.trip_id)} aria-label={`Load ${t.name}`}
                  className="flex w-full items-center justify-between p-4 text-left">
                  <span>
                    <span className="block font-semibold">{t.name}</span>
                    <span className="block text-sm text-muted-foreground">
                      {cityLabel(t.city)} · {t.n_bubbles} interests · {t.n_stamps} stamps{t.archetype_title ? ` · ${t.archetype_title}` : ""}
                    </span>
                  </span>
                  <span className="flex items-center gap-1 text-xs font-semibold uppercase text-primary">Load <ChevronRight className="size-4" aria-hidden /></span>
                </button>
                <button type="button" aria-expanded={peek === t.trip_id} onClick={() => setPeek(peek === t.trip_id ? null : t.trip_id)}
                  className="flex w-full items-center gap-1 px-4 pb-3 text-xs font-medium text-muted-foreground">
                  <ChevronDown className={`size-4 transition-transform ${peek === t.trip_id ? "" : "-rotate-90"}`} aria-hidden /> What this trip's DNA was
                </button>
                {peek === t.trip_id && (
                  <ul className="flex flex-wrap gap-1.5 px-4 pb-4" aria-label={`Interests of ${t.name}`}>
                    {t.bubble_names.map((n) => <li key={n} className="rounded-full border border-border bg-card px-2.5 py-1 text-xs">{n}</li>)}
                    {t.bubble_names.length === 0 && <li className="text-xs text-muted-foreground">No interests were saved for this trip.</li>}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      <Sheet open={open} onOpenChange={setOpen} title="Create New Trip" description="Your interests come with you: every trip uses the same set, and what the guide learns carries over.">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onCreate(name.trim(), city); setOpen(false); setName(""); }}>
          <label className="block text-sm font-medium">Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Weekend in…" className="mt-1 h-11 w-full rounded-2xl border border-border bg-background px-4 text-sm" />
          </label>
          <label className="block text-sm font-medium">City
            <select value={city} onChange={(e) => setCity(e.target.value)} className="mt-1 h-11 w-full rounded-2xl border border-border bg-background px-3 text-sm">
              {state.cities.map((c) => <option key={c} value={c}>{cityLabel(c)}</option>)}
              {added && !state.cities.includes(added.key) && <option value={added.key}>{added.label}</option>}
            </select>
          </label>
          {searching
            ? <CitySearch onPick={(key, label) => { setAdded({ key, label }); setCity(key); setSearching(false); }} />
            : <button type="button" onClick={() => setSearching(true)} className="text-sm font-semibold text-primary underline underline-offset-4">Another city…</button>}
          <Button type="submit" className="h-12 w-full rounded-2xl text-base">Create trip</Button>
        </form>
      </Sheet>
    </>
  );
}
