import { Plus } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Chip, Sheet } from "@/components/ui/sheet";
import type { ConstraintEntry, Trip } from "@/lib/types";

const PRESETS = ["Raining", "Tired", "Want to Shop"];

interface Props {
  open: boolean;
  trip: Trip;
  library: ConstraintEntry[];
  onToggle: (text: string, on: boolean) => void;
  onApply: () => void;
  onOpenChange: (open: boolean) => void;
}

/** "What's the situation?": constraints are toggles (open-ended); they change the board, never your tastes. */
export function ReplanSheet({ open, trip, library, onToggle, onApply, onOpenChange }: Props) {
  const [custom, setCustom] = useState(false);
  const [text, setText] = useState("");
  const isOn = (t: string) => trip.session_constraints.some((c) => c.text.toLowerCase() === t.toLowerCase());
  const frequent = library.filter((e) => !PRESETS.some((p) => p.toLowerCase() === e.text.toLowerCase())).sort((a, b) => b.uses - a.uses).slice(0, 6);
  const active = trip.session_constraints.filter((c) => !PRESETS.some((p) => p.toLowerCase() === c.text.toLowerCase()) && !frequent.some((f) => f.text.toLowerCase() === c.text.toLowerCase()));

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="What's the situation?" description="Constraints shape the next board. They never change what the guide thinks you like.">
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((p) => (
          <Chip key={p} active={isOn(p)} onClick={() => onToggle(p, !isOn(p))}>{p}</Chip>
        ))}
        {[...frequent.map((f) => f.text), ...active.map((a) => a.text)].map((t) => (
          <Chip key={t} active={isOn(t)} onClick={() => onToggle(t, !isOn(t))}>{t}</Chip>
        ))}
        {!custom && <Chip dashed onClick={() => setCustom(true)}><Plus className="size-4" aria-hidden /> Add another reason…</Chip>}
      </div>
      {custom && (
        <form
          className="mt-4 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) {
              onToggle(text.trim(), true);
              setText("");
              setCustom(false);
            }
          }}
        >
          <input
            autoFocus value={text} onChange={(e) => setText(e.target.value)} aria-label="Custom situation"
            placeholder="e.g. vegetarian only, with a stroller…"
            className="h-11 flex-1 rounded-2xl border border-border bg-background px-4 text-sm outline-none focus:ring-2 focus:ring-primary/30"
          />
          <Button type="submit" className="h-11 rounded-2xl" disabled={!text.trim()}>Add</Button>
        </form>
      )}
      <Button className="mt-6 h-12 w-full rounded-2xl text-base" onClick={onApply}>Replan with these</Button>
    </Sheet>
  );
}
