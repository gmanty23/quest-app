import { Check, ChevronDown, Info, MapPin, ScrollText, Sparkles, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { fitLabel, kmLabel } from "@/lib/format";
import { styleFor } from "@/lib/icons";
import type { Candidate, Card } from "@/lib/types";
import { BubbleChip } from "./BubbleChip";

interface CommonProps {
  candidate: Candidate;
  bubbleNames: Record<string, string>;
  bubbleStyles: Record<string, Record<string, string>>;
  anchorLabel?: string;
  onSetAnchor?: () => void;
  headerAction?: ReactNode;
  children?: ReactNode;
}

/** The shared look of a mission card (board and active missions): title, tags, main mission, Story & Context. */
export function CardShell({ candidate: c, bubbleNames, bubbleStyles, anchorLabel, onSetAnchor, headerAction, children, topExtra, className }: CommonProps & { topExtra?: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const km = kmLabel(c.distance_km, anchorLabel);
  return (
    <article className={`glass shadow-soft rounded-3xl border border-border/60 p-5 ${className ?? ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {topExtra}
          <h2 className="text-xl font-semibold leading-snug tracking-tight">{c.title}</h2>
        </div>
        {headerAction}
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {c.bubble_ids.map((id) => (
          <BubbleChip key={id} name={bubbleNames[id] ?? id} style={styleFor(bubbleStyles, id)} />
        ))}
        {c.llm_role === "wildcard" && c.new_tag && c.bubble_ids.length === 0 && (
          <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-amber-400 px-2.5 py-0.5 text-xs text-amber-700 dark:text-amber-300" data-testid="new-tag">
            <Sparkles className="size-3" aria-hidden />{c.new_tag} · new
          </span>
        )}
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
        <MapPin className="size-3.5" aria-hidden />
        <span>{c.neighborhood || c.osm_name || c.place_query}</span>
        {km ? <span>· {km}</span> : onSetAnchor ? (
          <button type="button" className="font-medium text-primary underline-offset-2 hover:underline" onClick={onSetAnchor}>
            · Set where you are
          </button>
        ) : null}
      </p>
      <p className="mt-3 text-sm">
        <span className="font-semibold">Main Mission:</span> {c.main_mission}
      </p>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="mt-3 flex w-full items-center justify-between rounded-2xl border border-border/60 bg-card px-4 py-3 text-sm font-semibold"
      >
        <span className="flex items-center gap-2"><ScrollText className="size-4 text-primary" aria-hidden />Story &amp; Context</span>
        <ChevronDown className={`size-4 text-primary transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <div className="mt-2 space-y-2 rounded-2xl bg-muted/50 px-4 py-3 text-sm">
          {c.summary && <p>{c.summary}</p>}
          {c.subquests && c.subquests.length > 0 && (
            <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
              {c.subquests.map((s) => <li key={s}>{s}</li>)}
            </ul>
          )}
        </div>
      )}
      {children}
    </article>
  );
}

interface QuestCardProps extends Omit<CommonProps, "candidate" | "headerAction" | "children"> {
  card: Card;
  busy?: boolean;
  onAccept: () => void;
  onDecline: () => void;
  onWhy?: () => void;
}

/** A board card: role label, Because/Testing badge, fit estimate (or an honest "no estimate"), Accept / Decline. */
export function QuestCard({ card, busy, onAccept, onDecline, onWhy, ...rest }: QuestCardProps) {
  const wild = card.role === "wildcard";
  return (
    <CardShell
      candidate={card.candidate}
      {...rest}
      headerAction={onWhy ? (
        <button type="button" onClick={onWhy} aria-label="Why this quest?" title="Why this quest?"
          className="shrink-0 rounded-full border border-border bg-card p-2 text-muted-foreground hover:text-primary">
          <Info className="size-4" aria-hidden />
        </button>
      ) : undefined}
      topExtra={
        <p className="mb-1 flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-primary">
          <span className={`rounded-full px-2 py-0.5 ${wild ? "bg-amber-500 text-white" : "bg-primary text-primary-foreground"}`} data-testid="role">
            {wild ? <><Sparkles className="mr-1 inline size-3" aria-hidden />Something new</> : card.role}
          </span>
          <span className="normal-case tracking-normal text-muted-foreground" data-testid="why">
            {wild ? `A test of a new idea: ${card.candidate.new_tag ?? ""}` : card.why}
          </span>
        </p>
      }
      className={wild ? "border-2 border-dashed border-amber-400/80" : undefined}
    >
      <p className="mt-3 text-xs text-muted-foreground" data-testid="fit" title="A fit estimate, not a calibrated probability">
        {fitLabel(card.p)}
      </p>
      <div className="mt-4 flex gap-3">
        <Button className="h-12 flex-1 rounded-2xl text-base" disabled={busy} onClick={onAccept}>
          <Check aria-hidden /> Accept Mission
        </Button>
        <Button variant="outline" className="h-12 rounded-2xl border-primary/25 px-5 text-base text-primary" disabled={busy} onClick={onDecline}>
          <X aria-hidden /> Decline
        </Button>
      </div>
    </CardShell>
  );
}
