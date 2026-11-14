import { Plus } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Chip, Sheet } from "@/components/ui/sheet";
import type { ConstraintEntry, DeclineReason, ReasonChoice } from "@/lib/types";

const CHIPS: { reason: DeclineReason; label: string }[] = [
  { reason: "too_expensive", label: "Too expensive" },
  { reason: "too_far", label: "Too far" },
  { reason: "not_interested", label: "Not interested" },
  { reason: "raining", label: "Raining" },
  { reason: "tired", label: "Too tired" },
  { reason: "battery", label: "Too social for today" },
];

interface Props {
  open: boolean;
  mode: "decline" | "abandon";
  library: ConstraintEntry[];
  onSubmit: (choice: ReasonChoice) => void;
  onOpenChange: (open: boolean) => void;
}

/** "Why pass on this?" (decline) / "Why abandon this quest?" (abandon). Reasons are open-ended: any text works. */
export function ReasonSheet({ open, mode, library, onSubmit, onOpenChange }: Props) {
  const [custom, setCustom] = useState(false);
  const [text, setText] = useState("");
  const frequent = [...library].sort((a, b) => b.uses - a.uses).slice(0, 6);

  function done(choice: ReasonChoice) {
    setCustom(false);
    setText("");
    onSubmit(choice);
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title={mode === "decline" ? "Why pass on this?" : "Why abandon this quest?"}>
      <div className="flex flex-wrap gap-2">
        {CHIPS.map((c) => (
          <Chip key={c.reason} onClick={() => done({ reason: c.reason })}>{c.label}</Chip>
        ))}
        {!custom && (
          <Chip dashed onClick={() => setCustom(true)}><Plus className="size-4" aria-hidden /> Add custom reason</Chip>
        )}
      </div>
      {frequent.length > 0 && (
        <div className="mt-5">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Frequent constraints</p>
          <div className="flex flex-wrap gap-2">
            {frequent.map((c) => (
              <Chip key={c.text} onClick={() => done({ reason: "custom", custom_text: c.text })}>{c.text}</Chip>
            ))}
          </div>
        </div>
      )}
      {custom && (
        <form
          className="mt-5 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) done({ reason: "custom", custom_text: text.trim() });
          }}
        >
          <input
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Tell your guide why…"
            aria-label="Custom reason"
            className="h-11 flex-1 rounded-2xl border border-border bg-background px-4 text-sm outline-none focus:ring-2 focus:ring-primary/30"
          />
          <Button type="submit" className="h-11 rounded-2xl" disabled={!text.trim()}>Send</Button>
        </form>
      )}
      {mode === "abandon" && (
        <Button variant="ghost" className="mt-5 w-full text-muted-foreground" onClick={() => done({})}>
          Abandon without a reason
        </Button>
      )}
    </Sheet>
  );
}
