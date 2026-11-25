import { Pin, RefreshCw, Star } from "lucide-react";
import { Sheet } from "@/components/ui/sheet";
import { cityLabel, doneIn } from "@/lib/format";
import { isBeingDrawn, useStampArt } from "@/lib/queries";
import type { Stamp as StampT, TripStampStyle } from "@/lib/types";
import { Stamp } from "./Stamp";

interface Props {
  stamp: StampT | null;
  styles: Record<string, Record<string, string>>;
  tripStyle?: TripStampStyle;
  artModes?: string[];
  /** pin to / unpin from the Traveler showcase (DECISIONS #133) */
  onPin?: (quest_id: string, pinned: boolean) => void;
  pinBusy?: boolean;
  onOpenChange: (open: boolean) => void;
}

/** Journal entry: the big stamp, rating, time taken, note and place. (Pinning was replaced by trophies, DECISIONS #124.) */
export function JournalDialog({ stamp, styles, tripStyle, artModes = [], onPin, pinBusy, onOpenChange }: Props) {
  const draw = useStampArt();
  const drawing = draw.isPending || (stamp != null && isBeingDrawn(stamp, artModes));
  return (
    <Sheet open={stamp != null} onOpenChange={onOpenChange} title={stamp?.title ?? "Journal entry"} description={stamp ? `${cityLabel(stamp.city)} · A collected memory` : undefined} variant="center">
      {stamp && (
        <div className="flex flex-col items-center gap-4 text-center">
          <Stamp stamp={stamp} styles={styles} size="large" tripStyle={tripStyle} drawing={drawing} />
          {onPin && (
            <button type="button" aria-pressed={stamp.pinned} disabled={pinBusy} onClick={() => onPin(stamp.quest_id, !stamp.pinned)}
              className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold disabled:opacity-50 ${stamp.pinned ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground"}`}>
              <Pin className={`size-3.5 ${stamp.pinned ? "fill-primary" : ""}`} aria-hidden /> {stamp.pinned ? "Pinned to Showcase" : "Pin to Showcase"}
            </button>
          )}
          {stamp.stars ? (
            <div className="flex gap-1" aria-label={`${stamp.stars} out of 5 stars`}>
              {[1, 2, 3, 4, 5].map((n) => <Star key={n} className={`size-5 ${n <= stamp.stars! ? "fill-primary text-primary" : "text-primary/25"}`} aria-hidden />)}
            </div>
          ) : null}
          {stamp.badge_motto && <p className="text-sm italic text-muted-foreground">“{stamp.badge_motto}”</p>}
          {doneIn(stamp.started_at, stamp.completed_at) && (
            <p className="rounded-full border-2 border-secondary px-3 py-1 text-xs font-semibold text-secondary" data-testid="done-in">
              ⏱ {doneIn(stamp.started_at, stamp.completed_at)}
            </p>
          )}
          <p className="text-xs text-muted-foreground">{[stamp.osm_name, stamp.neighborhood].filter(Boolean).join(" · ")}</p>
          {tripStyle && (
            <section className="w-full rounded-2xl border border-dashed border-border p-3 text-left" aria-label="Stamp picture" data-testid="stamp-art">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">This trip's stamp style</p>
              <p className="mt-1 text-xs text-muted-foreground">{tripStyle.art_style} · {tripStyle.ink_words}</p>
              <div className="mt-2 flex items-center gap-2">
                {artModes.length > 0 ? (
                  <button type="button" disabled={drawing} onClick={() => draw.mutate(stamp.quest_id)}
                    className="flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold disabled:opacity-50">
                    <RefreshCw className={`size-3 ${drawing ? "animate-spin" : ""}`} aria-hidden />
                    {drawing ? "Drawing…" : (stamp.art ?? {}).full ? "Draw again" : "Draw"}
                  </button>
                ) : (
                  <p className="text-[11px] text-muted-foreground">AI stamp pictures are off (Developer Mode → System).</p>
                )}
              </div>
              {draw.error && <p className="mt-2 text-xs text-destructive">{draw.error.message}</p>}
            </section>
          )}
          {stamp.note && (
            <div className="w-full text-left">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Personal note</p>
              <blockquote className="mt-1 border-l-2 border-primary/40 pl-4 font-serif text-lg italic">{stamp.note}</blockquote>
            </div>
          )}
        </div>
      )}
    </Sheet>
  );
}
