import { Pin, ThumbsUp, Trophy, Star } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";

export interface Reflection {
  stars: number | null;
  note: string;
  save_pref: boolean;
  pin: boolean; // show it in the Traveler showcase on the profile (DECISIONS #133)
}

interface Props {
  open: boolean;
  title: string;
  busy?: boolean;
  onSubmit: (r: Reflection) => void;
  onOpenChange: (open: boolean) => void;
}

/** "Mission Accomplished!": rating, note, Save to my preferences, Pin to Showcase. */
export function CompleteDialog({ open, title, busy, onSubmit, onOpenChange }: Props) {
  const [stars, setStars] = useState(0);
  const [note, setNote] = useState("");
  const [save, setSave] = useState(false);
  const [pin, setPin] = useState(false);
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="Mission Accomplished!" description={title} variant="center">
      <div className="flex flex-col items-center gap-4">
        <Trophy className="size-8 text-primary" aria-hidden />
        <div role="radiogroup" aria-label="Rating" className="flex gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n} star${n > 1 ? "s" : ""}`}
              onClick={() => setStars(stars === n ? 0 : n)}>
              <Star className={`size-9 ${n <= stars ? "fill-primary text-primary" : "text-primary/30"}`} aria-hidden />
            </button>
          ))}
        </div>
        <textarea value={note} onChange={(e) => setNote(e.target.value)} aria-label="Personal note" rows={3}
          placeholder="Add a personal note for your Passport…"
          className="w-full resize-none rounded-2xl border border-border bg-background px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-primary/30" />
        <button type="button" aria-pressed={save} onClick={() => setSave(!save)}
          className={`flex w-full items-center justify-center gap-2 rounded-2xl border px-4 py-3 text-sm font-medium ${save ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground"}`}>
          <ThumbsUp className="size-4" aria-hidden /> Save to my preferences
        </button>
        <button type="button" aria-pressed={pin} onClick={() => setPin(!pin)}
          className={`flex w-full items-center justify-center gap-2 rounded-2xl border px-4 py-3 text-sm font-medium ${pin ? "border-primary bg-primary/10 text-primary" : "border-border text-muted-foreground"}`}>
          <Pin className="size-4" aria-hidden /> Pin to Showcase
        </button>
        <Button className="h-12 w-full rounded-2xl text-base" disabled={busy}
          onClick={() => onSubmit({ stars: stars || null, note: note.trim(), save_pref: save, pin })}>
          Save to Passport
        </Button>
      </div>
    </Sheet>
  );
}
