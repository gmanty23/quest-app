import { useMutation } from "@tanstack/react-query";
import { MapPin, Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { CityMatch } from "@/lib/types";

interface Props {
  /** The added city's key and name, ready to be chosen like any destination. */
  onPick: (key: string, label: string) => void;
  disabled?: boolean;
}

/** "Any other city": type a name, choose the right place among its namesakes; the server prepares the city's file. */
export function CitySearch({ onPick, disabled }: Props) {
  const [q, setQ] = useState("");
  const search = useMutation({ mutationFn: api.searchCities });
  const add = useMutation({ mutationFn: api.addCity, onSuccess: (d) => onPick(d.key, d.label) });
  const busy = disabled || add.isPending;
  const error = add.error ?? search.error;
  const submit = () => { if (q.trim().length >= 2 && !search.isPending) { add.reset(); search.mutate(q.trim()); } };
  return (
    <div className="space-y-3">
      <div role="search" className="flex gap-2">
        {/* not a <form>: this also sits inside the Create New Trip form */}
        <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search any city" placeholder="Valencia, Seoul, Marrakesh…" maxLength={80}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } }}
          className="h-11 min-w-0 flex-1 rounded-2xl border border-border bg-card px-4 text-sm" />
        <Button type="button" variant="outline" className="h-11 rounded-2xl" onClick={submit} disabled={q.trim().length < 2 || search.isPending || busy}>
          <Search aria-hidden /> {search.isPending ? "Searching…" : "Search"}
        </Button>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
      {search.data && !search.isPending && (search.data.length === 0
        ? <p role="status" className="text-sm text-muted-foreground">No city with that name on the map. Check the spelling, or try its English name.</p>
        : (
          <ul aria-label="Cities found" className="space-y-2">
            {search.data.map((c: CityMatch) => (
              <li key={`${c.osm_id}-${c.lat}`}>
                <button type="button" disabled={busy} onClick={() => add.mutate(c)}
                  className="flex w-full items-center gap-2 rounded-2xl border border-border bg-card px-4 py-3 text-left transition hover:border-primary/50 hover:bg-primary/5 disabled:opacity-60">
                  <MapPin className="size-4 shrink-0 text-primary" aria-hidden />
                  <span className="min-w-0">
                    <span className="block font-semibold">{c.name}</span>
                    <span className="block text-xs text-muted-foreground">{[c.state !== c.name ? c.state : "", c.country !== c.name ? c.country : ""].filter(Boolean).join(", ")}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ))}
      <p className="text-xs text-muted-foreground">Experimental: Taipei and Tokyo were prepared by hand. For any other city the app uses open data, so small towns may get fewer or less precise quests.</p>
    </div>
  );
}
