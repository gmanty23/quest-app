import { Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { cityLabel } from "@/lib/format";
import type { Stamp as StampT } from "@/lib/types";
import { Stamp } from "./Stamp";

interface Props {
  stamp: StampT | null;
  styles: Record<string, Record<string, string>>;
  busy?: boolean;
  onPin: (quest_id: string, pinned: boolean) => void;
  onOpenChange: (open: boolean) => void;
}

/** Journal entry: the big stamp, rating, note, place and the Pin to Showcase toggle. (No photo yet: planned.) */
export function JournalDialog({ stamp, styles, busy, onPin, onOpenChange }: Props) {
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
          <p className="text-xs text-muted-foreground">{[stamp.osm_name, stamp.neighborhood].filter(Boolean).join(" · ")}</p>
          {stamp.note && (
            <div className="w-full text-left">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Personal note</p>
              <blockquote className="mt-1 border-l-2 border-primary/40 pl-4 font-serif text-lg italic">{stamp.note}</blockquote>
            </div>
          )}
          <Button variant="outline" className="h-12 w-full rounded-2xl" disabled={busy} aria-pressed={stamp.pinned}
            onClick={() => onPin(stamp.quest_id, !stamp.pinned)}>
            <Star className={stamp.pinned ? "fill-primary text-primary" : ""} aria-hidden /> {stamp.pinned ? "Pinned to Showcase" : "Pin to Showcase"}
          </Button>
        </div>
      )}
    </Sheet>
  );
}
