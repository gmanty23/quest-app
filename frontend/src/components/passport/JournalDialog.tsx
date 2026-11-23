import { Star } from "lucide-react";
import { Sheet } from "@/components/ui/sheet";
import { cityLabel, doneIn } from "@/lib/format";
import type { Stamp as StampT } from "@/lib/types";
import { Stamp } from "./Stamp";

interface Props {
  stamp: StampT | null;
  styles: Record<string, Record<string, string>>;
  onOpenChange: (open: boolean) => void;
}

/** Journal entry: the big stamp, rating, time taken, note and place. (Pinning was replaced by trophies, DECISIONS #111.) */
export function JournalDialog({ stamp, styles, onOpenChange }: Props) {
  return (
    <Sheet open={stamp != null} onOpenChange={onOpenChange} title={stamp?.title ?? "Journal entry"} description={stamp ? `${cityLabel(stamp.city)} · A collected memory` : undefined} variant="center">
      {stamp && (
        <div className="flex flex-col items-center gap-4 text-center">
          <Stamp stamp={stamp} styles={styles} size="large" />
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
