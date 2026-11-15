import { ChevronRight, Plus } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { cityLabel } from "@/lib/format";
import type { StateView } from "@/lib/types";

interface Props {
  state: StateView;
  onSwitch: (trip_id: string) => void;
  onCreate: (name: string, city: string, copyFrom?: string) => void;
}

/** Create New Trip (city + name) and Past Trip Loadouts (Load switches the active trip). */
export function TripList({ state, onSwitch, onCreate }: Props) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [city, setCity] = useState(state.trip.city);
  const [copyFrom, setCopyFrom] = useState("");  // "" = start blank
  const others = state.trips.filter((t) => t.trip_id !== state.trip.trip_id);
  return (
    <>
      <Button className="h-12 w-full rounded-2xl text-base" onClick={() => { setCity(state.trip.city); setCopyFrom(""); setName(""); setOpen(true); }}><Plus aria-hidden /> Create New Trip</Button>
      {others.length > 0 && (
        <section className="mt-6" aria-label="Past trip loadouts">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Past trip loadouts</p>
          <ul className="space-y-2">
            {others.map((t) => (
              <li key={t.trip_id}>
                <button type="button" onClick={() => onSwitch(t.trip_id)} aria-label={`Load ${t.name}`}
                  className="glass flex w-full items-center justify-between rounded-2xl border border-border/60 p-4 text-left">
                  <span>
                    <span className="block font-semibold">{t.name}</span>
                    <span className="block text-sm text-muted-foreground">{cityLabel(t.city)} · {t.n_bubbles} interests · {t.n_stamps} stamps</span>
                  </span>
                  <span className="flex items-center gap-1 text-xs font-semibold uppercase text-primary">Load <ChevronRight className="size-4" aria-hidden /></span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <Sheet open={open} onOpenChange={setOpen} title="Create New Trip" description="Each trip has its own interests. Start blank, or load another trip's set and drop what doesn't apply.">
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); onCreate(name.trim(), city, copyFrom || undefined); setOpen(false); setName(""); setCopyFrom(""); }}>
          <label className="block text-sm font-medium">Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Weekend in…" className="mt-1 h-11 w-full rounded-2xl border border-border bg-background px-4 text-sm" />
          </label>
          <label className="block text-sm font-medium">City
            <select value={city} onChange={(e) => setCity(e.target.value)} className="mt-1 h-11 w-full rounded-2xl border border-border bg-background px-3 text-sm">
              {state.cities.map((c) => <option key={c} value={c}>{cityLabel(c)}</option>)}
            </select>
          </label>
          <label className="block text-sm font-medium">Interests
            <select value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)} aria-label="Starting interests"
              className="mt-1 h-11 w-full rounded-2xl border border-border bg-background px-3 text-sm">
              <option value="">Start blank</option>
              {state.trips.map((t) => <option key={t.trip_id} value={t.trip_id}>Load from: {t.name} ({t.n_bubbles})</option>)}
            </select>
          </label>
          <Button type="submit" className="h-12 w-full rounded-2xl text-base">Create trip</Button>
        </form>
      </Sheet>
    </>
  );
}
