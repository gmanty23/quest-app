import { Crosshair, LoaderCircle, MapPin, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { api } from "@/lib/api";
import { currentPosition, filterLandmarks, nearestLandmarks } from "@/lib/geo";
import type { Anchor, Landmark } from "@/lib/types";

interface Props {
  open: boolean;
  landmarks: Landmark[];
  anchor: Anchor | null | undefined;
  onPick: (a: Anchor | null) => void;
  onOpenChange: (open: boolean) => void;
  /** Search beyond the landmark list (the backend's map search); injectable for tests. */
  search?: (q: string) => Promise<Landmark[]>;
}

type Row = Landmark & { km?: number };

/**
 * "I'm near…" (DECISIONS #118): type a place (landmarks first, then the map search), or press "Use my location" once to
 * see the nearest landmarks. The browser's position is asked only on that press and never tracked.
 */
export function AnchorPicker({ open, landmarks, anchor, onPick, onOpenChange, search = api.searchPlaces }: Props) {
  const [query, setQuery] = useState("");
  const [remote, setRemote] = useState<Landmark[]>([]);
  const [searching, setSearching] = useState(false);
  const [here, setHere] = useState<{ lat: number; lng: number } | null>(null);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  const q = query.trim();
  useEffect(() => {
    if (q.length < 2) return;
    let live = true;
    const id = window.setTimeout(() => {
      setSearching(true);
      search(q)
        .then((rows) => live && setRemote(rows))
        .catch(() => live && setRemote([]))
        .finally(() => live && setSearching(false));
    }, 350);
    return () => { live = false; window.clearTimeout(id); };
  }, [q, search]);

  const local = filterLandmarks(q, landmarks);
  const typed: Row[] = q.length < 2 ? [] : [...local, ...remote.filter((r) => !local.some((l) => l.name === r.name))].slice(0, 7);
  const near: Row[] = here ? nearestLandmarks(here.lat, here.lng, landmarks) : [];

  function pick(r: Landmark) {
    onPick({ lat: r.lat, lng: r.lng, label: r.name });
  }
  async function locate() {
    setLocating(true);
    setGeoError(null);
    try {
      setHere(await currentPosition());
    } catch (e) {
      setGeoError((e as Error).message);
    } finally {
      setLocating(false);
    }
  }

  const list = (rows: Row[], label: string) => (
    <ul aria-label={label} className="mt-2 divide-y divide-border/60 overflow-hidden rounded-2xl border border-border bg-card">
      {rows.map((r) => (
        <li key={`${r.name}-${r.lat}`}>
          <button type="button" onClick={() => pick(r)} className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm hover:bg-muted">
            <MapPin className="size-4 shrink-0 text-primary" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{r.name}</span>
              {r.neighborhood && <span className="block truncate text-xs text-muted-foreground">{r.neighborhood}</span>}
            </span>
            {r.km != null && <span className="shrink-0 text-xs text-muted-foreground">{r.km < 0.1 ? "<0.1" : r.km.toFixed(1)} km</span>}
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="I'm near…" description="Type a place, or use your location once. Distances are measured from here.">
      <label className="relative block">
        <span className="sr-only">Where are you?</span>
        <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Type a place, e.g. Longshan Temple"
          aria-label="Where are you?" autoComplete="off"
          className="h-12 w-full rounded-2xl border-2 border-foreground/80 bg-background pl-10 pr-10 text-sm outline-none focus:ring-2 focus:ring-primary/40" />
        {searching && <LoaderCircle className="absolute right-3.5 top-1/2 size-4 -translate-y-1/2 animate-spin text-muted-foreground" aria-label="Searching" />}
      </label>
      {q.length >= 2 && (typed.length > 0 ? list(typed, "Matching places") : !searching && (
        <p className="mt-3 text-sm text-muted-foreground">No place found with that name in this city. Try another spelling.</p>
      ))}

      {q.length < 2 && (
        <>
          <Button variant="outline" className="mt-3 h-12 w-full rounded-2xl" onClick={locate} disabled={locating}>
            {locating ? <LoaderCircle className="animate-spin" aria-hidden /> : <Crosshair aria-hidden />} Use my location
          </Button>
          {geoError && <p role="alert" className="mt-2 text-sm text-muted-foreground">{geoError}</p>}
          {here && (
            <>
              <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Landmarks near you</p>
              {list(near, "Landmarks near you")}
              <Button variant="ghost" className="mt-2 w-full" onClick={() => onPick({ ...here, label: "My location" })}>
                Use my exact spot instead
              </Button>
            </>
          )}
        </>
      )}
      {anchor && <Button variant="ghost" className="mt-3 w-full text-muted-foreground" onClick={() => onPick(null)}>Clear “{anchor.label}”</Button>}
    </Sheet>
  );
}
