import * as Dialog from "@radix-ui/react-dialog";
import { Camera, Clock, Flag, Stamp as StampIcon, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cityLabel, minutesLabel } from "@/lib/format";
import { earnedSince, TIER_COLORS, TIER_NAMES } from "@/lib/trophies";
import type { SubquestProof, Trophy } from "@/lib/types";
import { TrophyBadge } from "@/components/trophies/TrophyBadge";
import { TripGallery } from "./TripGallery";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tripId: string;
  tripName: string;
  city: string;
  proofs: SubquestProof[];
  stamps: number;
  /** Minutes spent on completed missions (accept → complete), when known. */
  minutes?: number;
  /** All trophies; the recap shows the tiers earned since `since` (the trip's start). */
  trophies?: Trophy[];
  since?: string;
}

/**
 * "Finish trip": a full-screen summary of what the traveller achieved, with the trip's BeReal gallery. Finishing changes
 * nothing in the data: the trip stays open, and the same gallery is always in Passport.
 */
export function TripRecap({ open, onOpenChange, tripId, tripName, city, proofs, stamps, minutes = 0, trophies = [], since = "" }: Props) {
  const won = earnedSince(trophies, since);
  const missions = new Set(proofs.map((p) => p.quest_id)).size;
  const photos = proofs.reduce((n, p) => n + 1 + (p.front ? 1 : 0), 0);
  const stats: [typeof Camera, number | string, string][] = [
    [StampIcon, stamps, stamps === 1 ? "stamp" : "stamps"],
    [Flag, missions, missions === 1 ? "mission in photos" : "missions in photos"],
    [Camera, photos, photos === 1 ? "photo" : "photos"],
    ...(minutes > 0 ? [[Clock, minutesLabel(Math.max(1, minutes)), "on missions"] as [typeof Camera, string, string]] : []),
  ];
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Content aria-describedby={undefined}
          className="fixed inset-0 z-50 mx-auto max-w-md overflow-y-auto bg-background px-6 pb-10 pt-8 outline-none data-[state=open]:animate-in data-[state=open]:fade-in-0">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">Trip complete · {cityLabel(city)}</p>
              <Dialog.Title className="mt-1 font-display text-4xl font-extrabold leading-none tracking-tight">That's a wrap{tripName ? `, ${tripName}` : ""}!</Dialog.Title>
            </div>
            <Dialog.Close className="rounded-full border-2 border-foreground p-2 text-foreground hover:bg-accent" aria-label="Close">
              <X className="size-4" />
            </Dialog.Close>
          </div>
          <ul className={`my-6 grid gap-2 ${minutes > 0 ? "grid-cols-2" : "grid-cols-3"}`} aria-label="Trip summary">
            {stats.map(([Icon, n, label]) => (
              <li key={label} className="rounded-2xl border-2 border-foreground/85 bg-card p-3 text-center shadow-sticker-sm odd:-rotate-1 even:rotate-1">
                <Icon className="mx-auto size-5 text-primary" aria-hidden />
                <p className="mt-1 font-display text-2xl font-bold">{n}</p>
                <p className="text-[11px] leading-tight text-muted-foreground">{label}</p>
              </li>
            ))}
          </ul>
          {won.length > 0 && (
            <section aria-label="Trophies this trip" className="mb-6">
              <h3 className="font-display text-lg font-bold">Trophies this trip</h3>
              <ul className="mt-2 flex flex-wrap gap-3">
                {won.map(({ trophy, tier }) => (
                  <li key={`${trophy.id}-${tier}`} className="flex w-20 flex-col items-center gap-1 text-center">
                    <TrophyBadge trophy={{ ...trophy, level: tier + 1 }} show="earned" />
                    <span className="mt-1 text-[11px] font-bold leading-tight">{trophy.name}</span>
                    <span className="sr-only">{TIER_NAMES[tier]}</span>
                    <span className="h-1 w-8 rounded-full" style={{ background: TIER_COLORS[tier] }} aria-hidden />
                  </li>
                ))}
              </ul>
            </section>
          )}
          <TripGallery tripId={tripId} proofs={proofs} empty="No photos on this trip. Next time, tick your mission steps with a photo to fill this page." />
          <Button className="mt-8 h-12 w-full rounded-2xl" onClick={() => onOpenChange(false)}>Back to my trip</Button>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
