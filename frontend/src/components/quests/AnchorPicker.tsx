import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import type { Anchor, Landmark } from "@/lib/types";

interface Props {
  open: boolean;
  landmarks: Landmark[];
  anchor: Anchor | null | undefined;
  onPick: (a: Anchor | null) => void;
  onOpenChange: (open: boolean) => void;
}

/** Manual "I'm near…": no location tracking, you tell the guide where you are (or tap the map). */
export function AnchorPicker({ open, landmarks, anchor, onPick, onOpenChange }: Props) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="I'm near…" description="Pick a landmark, or tap the map. Distances are measured from here.">
      <label className="block text-sm font-medium" htmlFor="anchor-select">Landmark</label>
      <select
        id="anchor-select"
        className="mt-2 h-11 w-full rounded-2xl border border-border bg-background px-3 text-sm"
        value={anchor?.label ?? ""}
        onChange={(e) => {
          const lm = landmarks.find((l) => l.name === e.target.value);
          if (lm) onPick({ lat: lm.lat, lng: lm.lng, label: lm.name });
        }}
      >
        <option value="" disabled>Choose where you are…</option>
        {anchor && !landmarks.some((l) => l.name === anchor.label) && <option value={anchor.label}>{anchor.label}</option>}
        {landmarks.map((l) => <option key={l.name} value={l.name}>{l.name}</option>)}
      </select>
      {anchor && <Button variant="ghost" className="mt-4 w-full text-muted-foreground" onClick={() => onPick(null)}>Clear my location</Button>}
    </Sheet>
  );
}
