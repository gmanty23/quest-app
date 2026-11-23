import * as Dialog from "@radix-ui/react-dialog";
import { Camera, Flag, Stamp as StampIcon, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cityLabel } from "@/lib/format";
import type { SubquestProof } from "@/lib/types";
import { TripGallery } from "./TripGallery";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tripId: string;
  tripName: string;
  city: string;
  proofs: SubquestProof[];
  stamps: number;
}

/**
 * "Finish trip": a full-screen summary of what the traveller achieved, with the trip's BeReal gallery. Finishing changes
 * nothing in the data: the trip stays open, and the same gallery is always in Passport.
 */
export function TripRecap({ open, onOpenChange, tripId, tripName, city, proofs, stamps }: Props) {
  const missions = new Set(proofs.map((p) => p.quest_id)).size;
  const photos = proofs.reduce((n, p) => n + 1 + (p.front ? 1 : 0), 0);
  const stats: [typeof Camera, number, string][] = [
    [StampIcon, stamps, stamps === 1 ? "stamp" : "stamps"],
    [Flag, missions, missions === 1 ? "mission in photos" : "missions in photos"],
    [Camera, photos, photos === 1 ? "photo" : "photos"],
  ];
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Content aria-describedby={undefined}
          className="fixed inset-0 z-50 mx-auto max-w-md overflow-y-auto bg-background px-6 pb-10 pt-8 outline-none data-[state=open]:animate-in data-[state=open]:fade-in-0">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">Trip complete · {cityLabel(city)}</p>
              <Dialog.Title className="mt-1 text-3xl font-semibold leading-tight tracking-tight">That's a wrap{tripName ? `, ${tripName}` : ""}!</Dialog.Title>
            </div>
            <Dialog.Close className="rounded-full border border-border/60 p-2 text-muted-foreground hover:text-foreground" aria-label="Close">
              <X className="size-4" />
            </Dialog.Close>
          </div>
          <ul className="my-6 grid grid-cols-3 gap-2" aria-label="Trip summary">
            {stats.map(([Icon, n, label]) => (
              <li key={label} className="rounded-2xl border border-border/60 bg-card p-3 text-center">
                <Icon className="mx-auto size-5 text-primary" aria-hidden />
                <p className="mt-1 text-2xl font-semibold">{n}</p>
                <p className="text-[11px] leading-tight text-muted-foreground">{label}</p>
              </li>
            ))}
          </ul>
          <TripGallery tripId={tripId} proofs={proofs} empty="No photos on this trip. Next time, tick your mission steps with a photo to fill this page." />
          <Button className="mt-8 h-12 w-full rounded-2xl" onClick={() => onOpenChange(false)}>Back to my trip</Button>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
