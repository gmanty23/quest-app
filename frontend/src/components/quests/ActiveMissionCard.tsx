import { BookOpen, Camera, RotateCcw, Timer, Trash2, Trophy, X } from "lucide-react";
import { useState } from "react";
import { BeRealCapture } from "@/components/proofs/BeRealCapture";
import { BeRealPhoto } from "@/components/proofs/BeRealPhoto";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { photoUrl } from "@/lib/api";
import { formatElapsed } from "@/lib/format";
import { useNow } from "@/lib/useNow";
import { useProof, useUnproof } from "@/lib/queries";
import type { Candidate, SubquestProof } from "@/lib/types";
import { PhraseCards, StepIcon } from "./MissionVisuals";
import { CardShell } from "./QuestCard";

interface Props {
  candidate: Candidate;
  bubbleNames: Record<string, string>;
  bubbleStyles: Record<string, Record<string, string>>;
  anchorLabel?: string;
  tripId: string;
  /** This trip's step photos (all missions); the card shows the ones of its own quest. */
  proofs: SubquestProof[];
  /** When the mission was accepted (ISO): the live timer (DECISIONS #119). */
  startedAt?: string | null;
  onComplete: () => void;
  onAbandon: () => void;
  onNotes: () => void;
  onError?: (e: Error) => void;
  loadDetails?: () => Promise<unknown>;
}

/**
 * An accepted mission: the subquest checklist, Complete, Abandon, Field Notes. A step is ticked only by a BeReal photo
 * (back camera + selfie), stored by the backend and collected in the trip gallery (Passport).
 */
/** "Active 0:42:10" since the accept; amber once past the code's upper time estimate. */
function MissionTimer({ startedAt, estMax }: { startedAt: string; estMax?: number | null }) {
  const now = useNow(1000);
  const ms = now - Date.parse(startedAt);
  if (!Number.isFinite(ms)) return null;
  const late = estMax != null && ms > estMax * 60_000;
  return (
    <p className={`mt-2 inline-flex items-center gap-1.5 rounded-full border-2 px-3 py-1 font-mono text-sm font-semibold tabular-nums ${late ? "border-amber-600 bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200" : "border-secondary bg-secondary/10 text-secondary"}`}
      data-testid="timer" role="timer" aria-label="Time since you accepted">
      <Timer className="size-4" aria-hidden /> Active {formatElapsed(ms)}{late ? " · taking longer than planned" : ""}
    </p>
  );
}

export function ActiveMissionCard({ candidate: c, tripId, proofs, startedAt, onComplete, onAbandon, onNotes, onError, ...rest }: Props) {
  const [shooting, setShooting] = useState<number | null>(null);
  const [viewing, setViewing] = useState<number | null>(null);
  const proof = useProof();
  const unproof = useUnproof();
  const steps = c.subquests ?? [];
  const byStep = new Map(proofs.filter((p) => p.quest_id === c.quest_id).map((p) => [p.step, p]));
  const done = steps.filter((_, i) => byStep.has(i)).length;
  const url = (name: string) => photoUrl(tripId, name);
  const viewed = viewing != null ? byStep.get(viewing) : undefined;

  function post(step: number, back: string, front: string | null) {
    proof.mutate({ quest_id: c.quest_id, step, back, front }, { onSuccess: () => setShooting(null), onError });
  }

  return (
    <CardShell
      candidate={c}
      {...rest}
      metaExtra={startedAt ? <MissionTimer startedAt={startedAt} estMax={c.est_max} /> : undefined}
      headerAction={
        <button type="button" onClick={onNotes} aria-label="Open Field Notes"
          className="shrink-0 rounded-full border-2 border-foreground bg-card shadow-sticker-sm hover:bg-accent p-2.5 text-primary">
          <BookOpen className="size-5" aria-hidden />
        </button>
      }
    >
      <div className="mt-5 flex items-baseline justify-between">
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Subquests</p>
        {steps.length > 0 && <p className="text-xs text-muted-foreground" data-testid="steps-done">{done}/{steps.length} proved</p>}
      </div>
      {steps.length === 0 && (
        <p className="mt-1 text-xs text-muted-foreground" data-testid="no-steps">The steps appear when the full mission is written: open “Story &amp; mission”.</p>
      )}
      {steps.length > 0 && done === 0 && (
        <p className="mt-1 text-xs text-muted-foreground">Snap a photo at each step to tick it, BeReal-style: your view and your face.</p>
      )}
      <ul className="mt-1 divide-y divide-border/60">
        {steps.map((s, i) => {
          const p = byStep.get(i);
          return (
            <li key={`${i}-${s}`}>
              <button type="button" role="checkbox" aria-checked={!!p}
                aria-label={p ? `${s}: proved, view the photo` : `${s}: take a photo to tick`}
                onClick={() => (p ? setViewing(i) : setShooting(i))}
                className="flex w-full items-center gap-3 py-3 text-left text-sm">
                {p ? (
                  <BeRealPhoto back={url(p.back)} front={p.front ? url(p.front) : null} alt={s} size="thumb" className="size-10 shrink-0" />
                ) : (
                  <span className="grid size-10 shrink-0 place-items-center rounded-lg border-2 border-dashed border-primary/40 text-primary">
                    <Camera className="size-4" aria-hidden />
                  </span>
                )}
                <StepIcon text={s} />
                <span className={p ? "text-muted-foreground line-through" : ""}>{s}</span>
              </button>
              {!p && <div className="-mt-1 mb-3"><PhraseCards phrases={(c.step_phrases ?? []).filter((x) => x.step === i)} /></div>}
            </li>
          );
        })}
      </ul>
      <Button className="mt-4 h-12 w-full rounded-2xl text-base" onClick={onComplete}><Trophy aria-hidden /> Complete Mission</Button>
      <Button variant="outline" className="mt-2 h-12 w-full rounded-2xl border-primary/25 text-base text-primary" onClick={onAbandon}>
        <X aria-hidden /> Abandon Quest
      </Button>

      {shooting != null && (
        <BeRealCapture key={shooting} open step={steps[shooting] ?? ""} prompt={c.photo_prompts?.[shooting]} busy={proof.isPending}
          onOpenChange={(o) => !o && setShooting(null)} onSubmit={(b, f) => post(shooting, b, f)} />
      )}
      <Sheet open={viewed != null} onOpenChange={(o) => !o && setViewing(null)} title="Step proved" description={viewed?.step_text} variant="center">
        {viewed && viewing != null && (
          <div className="flex flex-col gap-3">
            {viewed.prompt && <p className="font-display text-sm font-semibold">📸 {viewed.prompt}</p>}
            <BeRealPhoto back={url(viewed.back)} front={viewed.front ? url(viewed.front) : null} alt={viewed.step_text} size="large" />
            <div className="flex gap-2">
              <Button variant="outline" className="h-12 flex-1 rounded-2xl" onClick={() => { setShooting(viewing); setViewing(null); }}>
                <RotateCcw aria-hidden /> Retake
              </Button>
              <Button variant="outline" className="h-12 flex-1 rounded-2xl text-destructive" disabled={unproof.isPending}
                onClick={() => unproof.mutate({ quest_id: c.quest_id, step: viewing }, { onSuccess: () => setViewing(null), onError })}>
                <Trash2 aria-hidden /> Untick
              </Button>
            </div>
          </div>
        )}
      </Sheet>
    </CardShell>
  );
}
