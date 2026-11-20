import { BookOpen, Trophy, X } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { safeStorage } from "@/lib/format";
import type { Candidate } from "@/lib/types";
import { StepIcon } from "./MissionVisuals";
import { CardShell } from "./QuestCard";

const key = (id: string) => `quest:ticks:${id}`;

function loadTicks(id: string): string[] {
  try {
    return JSON.parse(safeStorage()?.getItem(key(id)) ?? "[]") as string[];
  } catch {
    return [];
  }
}

interface Props {
  candidate: Candidate;
  bubbleNames: Record<string, string>;
  bubbleStyles: Record<string, Record<string, string>>;
  anchorLabel?: string;
  onComplete: () => void;
  onAbandon: () => void;
  onNotes: () => void;
  loadDetails?: () => Promise<unknown>;
}

/** An accepted mission: subquest checklist (ticks live in localStorage only), Complete, Abandon, Field Notes. */
export function ActiveMissionCard({ candidate: c, onComplete, onAbandon, onNotes, ...rest }: Props) {
  const [ticks, setTicks] = useState<string[]>(() => loadTicks(c.quest_id));

  function toggle(s: string) {
    const next = ticks.includes(s) ? ticks.filter((t) => t !== s) : [...ticks, s];
    setTicks(next);
    try {
      safeStorage()?.setItem(key(c.quest_id), JSON.stringify(next));
    } catch {
      /* storage unavailable: ticks just stay in memory */
    }
  }

  return (
    <CardShell
      candidate={c}
      {...rest}
      headerAction={
        <button type="button" onClick={onNotes} aria-label="Open Field Notes"
          className="shrink-0 rounded-full border border-primary/25 bg-card p-2.5 text-primary">
          <BookOpen className="size-5" aria-hidden />
        </button>
      }
    >
      <p className="mt-5 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Subquests</p>
      {(c.subquests ?? []).length === 0 && (
        <p className="mt-1 text-xs text-muted-foreground" data-testid="no-steps">The steps appear when the full mission is written: open “Story &amp; mission”.</p>
      )}
      <ul className="mt-1 divide-y divide-border/60">
        {(c.subquests ?? []).map((s) => (
          <li key={s}>
            <button type="button" role="checkbox" aria-checked={ticks.includes(s)} onClick={() => toggle(s)}
              className="flex w-full items-center gap-3 py-3 text-left text-sm">
              <span className={`grid size-6 shrink-0 place-items-center rounded-full border-2 ${ticks.includes(s) ? "border-primary bg-primary text-primary-foreground" : "border-primary/30"}`}>
                {ticks.includes(s) ? "✓" : ""}
              </span>
              <StepIcon text={s} />
              <span className={ticks.includes(s) ? "text-muted-foreground line-through" : ""}>{s}</span>
            </button>
          </li>
        ))}
      </ul>
      <Button className="mt-4 h-12 w-full rounded-2xl text-base" onClick={onComplete}><Trophy aria-hidden /> Complete Mission</Button>
      <Button variant="outline" className="mt-2 h-12 w-full rounded-2xl border-primary/25 text-base text-primary" onClick={onAbandon}>
        <X aria-hidden /> Abandon Quest
      </Button>
    </CardShell>
  );
}
