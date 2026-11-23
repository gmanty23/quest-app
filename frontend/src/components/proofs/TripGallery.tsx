import { useState } from "react";
import { Sheet } from "@/components/ui/sheet";
import { photoUrl } from "@/lib/api";
import type { SubquestProof } from "@/lib/types";
import { groupByQuest } from "@/lib/gallery";
import { BeRealPhoto } from "./BeRealPhoto";

interface Props {
  tripId: string;
  proofs: SubquestProof[];
  empty?: string;
}

/** The trip's BeReal photos, one section per mission; tap a photo for the full view (tap its inset to swap). */
export function TripGallery({ tripId, proofs, empty = "No photos yet. Tick a mission step with a photo to start your gallery." }: Props) {
  const [open, setOpen] = useState<SubquestProof | null>(null);
  const url = (n: string) => photoUrl(tripId, n);
  if (proofs.length === 0) {
    return <p className="rounded-3xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground" data-testid="gallery-empty">{empty}</p>;
  }
  return (
    <div className="space-y-6" data-testid="trip-gallery">
      {groupByQuest(proofs).map((g) => (
        <section key={g.quest_id} aria-label={g.title}>
          <h3 className="font-display text-lg font-bold">{g.title}</h3>
          {g.place && <p className="text-xs text-muted-foreground">{g.place}</p>}
          <ul className="mt-3 grid grid-cols-2 gap-4">
            {g.proofs.map((p, i) => (
              <li key={`${p.quest_id}-${p.step}`} className={i % 2 ? "rotate-1" : "-rotate-1"}>
                <button type="button" className="polaroid w-full text-left transition-transform hover:rotate-0 hover:scale-[1.02]" onClick={() => setOpen(p)} aria-label={`Open the photo of ${p.step_text}`}>
                  <BeRealPhoto back={url(p.back)} front={p.front ? url(p.front) : null} alt={p.step_text} className="rounded-sm" />
                  <span className="mt-1.5 line-clamp-2 block font-display text-xs font-semibold leading-snug">{p.step_text}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <Sheet open={open != null} onOpenChange={(o) => !o && setOpen(null)} title={open?.quest_title || "Photo"} description={open?.step_text} variant="center">
        {open && (
          <div className="flex flex-col gap-2">
            {open.prompt && <p className="font-display text-sm font-semibold">📸 {open.prompt}</p>}
            <BeRealPhoto key={`${open.quest_id}-${open.step}`} back={url(open.back)} front={open.front ? url(open.front) : null} alt={open.step_text} size="large" />
            {open.taken_at && <p className="text-center text-xs text-muted-foreground">{new Date(open.taken_at).toLocaleString()}</p>}
          </div>
        )}
      </Sheet>
    </div>
  );
}
