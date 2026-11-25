import { Check, ChevronDown, Clock, Info, Link2, MapPin, ScrollText, Sparkles, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { estimateLabel, fitLabel, kmLabel } from "@/lib/format";
import { styleFor } from "@/lib/icons";
import type { Candidate, Card } from "@/lib/types";
import { BubbleChip } from "./BubbleChip";
import { PlacePhoto, StepList, Story } from "./MissionVisuals";

interface CommonProps {
  candidate: Candidate;
  bubbleNames: Record<string, string>;
  bubbleStyles: Record<string, Record<string, string>>;
  anchorLabel?: string;
  onSetAnchor?: () => void;
  headerAction?: ReactNode;
  children?: ReactNode;
  /** Two-stage missions (Phase 2 P4): asks the backend to write the full mission; resolves when it is in the state. */
  loadDetails?: () => Promise<unknown>;
  /** Under the meta line (the active mission's timer). */
  metaExtra?: ReactNode;
}

/** The shared look of a mission card (board and active missions): title, tags, main mission, Story & Context. */
export function CardShell({ candidate: c, bubbleNames, bubbleStyles, anchorLabel, onSetAnchor, headerAction, children, topExtra, className, loadDetails, metaExtra }: CommonProps & { topExtra?: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const km = kmLabel(c.distance_km, anchorLabel, c.place_approx);
  const est = estimateLabel(c.est_min, c.est_max);
  const ready = c.has_details || (!c.hook && !!c.main_mission); // old boards (before P4) carry the mission already

  function fetchDetails() {
    if (ready || !loadDetails || loading) return;
    setLoading(true);
    setError(null);
    loadDetails()
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "The guide couldn't write this mission right now."))
      .finally(() => setLoading(false));
  }

  function toggle() {
    const next = !open;
    setOpen(next);
    if (next) fetchDetails();
  }

  return (
    <article className={`ticket relative rounded-3xl border-2 border-foreground/85 bg-card p-5 shadow-sticker ${className ?? ""}`}>
      {/* the place's photo is shown right away (DECISIONS #121), with its credit */}
      {c.photo && <div className="-mx-5 -mt-5 mb-4 overflow-hidden rounded-t-[1.35rem] border-b-2 border-foreground/85"><PlacePhoto photo={c.photo} place={c.osm_name || c.place_query} variant="header" /></div>}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {topExtra}
          <h2 className="font-display text-[1.35rem] font-bold leading-tight tracking-tight">{c.title}</h2>
        </div>
        {headerAction}
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {c.bubble_ids.map((id) => (
          <BubbleChip key={id} name={bubbleNames[id] ?? id} style={styleFor(bubbleStyles, id)} />
        ))}
        {c.talk && (
          <span className="inline-flex -rotate-1 items-center gap-1 rounded-full border-2 border-secondary bg-secondary px-2.5 py-0.5 text-xs font-bold text-secondary-foreground" data-testid="speak-local">
            <span aria-hidden>🗣</span> Speak local
          </span>
        )}
        {c.llm_role === "wildcard" && c.new_tag && c.bubble_ids.length === 0 && (
          <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-amber-400 px-2.5 py-0.5 text-xs text-amber-700 dark:text-amber-300" data-testid="new-tag">
            <Sparkles className="size-3" aria-hidden />{c.new_tag} · new
          </span>
        )}
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
        <MapPin className="size-3.5" aria-hidden />
        <span>{c.neighborhood || c.osm_name || c.place_query}</span>
        {c.place_approx && (
          <span className="rounded-full border border-dashed border-muted-foreground/60 px-1.5 text-[10px] font-semibold"
            title="The map could not find this exact place: it is shown at its neighbourhood" data-testid="approx-place">
            approximate location
          </span>
        )}
        {km ? <span>· {km}</span> : onSetAnchor ? (
          <button type="button" className="font-medium text-primary underline-offset-2 hover:underline" onClick={onSetAnchor}>
            · Set where you are
          </button>
        ) : null}
        {est && <span className="inline-flex items-center gap-1" data-testid="estimate"><Clock className="size-3.5" aria-hidden />{est}</span>}
      </p>
      {metaExtra}
      {ready && c.main_mission ? (
        <p className="mt-3 text-sm">
          <span className="font-semibold">Main Mission:</span> {c.main_mission}
        </p>
      ) : (
        <p className="mt-3 text-sm" data-testid="hook">{c.hook}</p>
      )}
      {(() => {
        const ev = (c.sources ?? []).find((s) => s.kind === "event");
        return ev ? (
          <p className="mt-2 rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100" data-testid="event">
            <span className="mr-1.5 rounded-full bg-emerald-600 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-white">Today</span>
            <a href={ev.url} target="_blank" rel="noreferrer" className="font-medium underline-offset-2 hover:underline">{ev.title}</a>
            {ev.text ? <span> · {ev.text}</span> : null}
            <span className="block text-[10px] opacity-80">Dates and times from the event page: check it before going.</span>
          </p>
        ) : null;
      })()}
      {c.angle && (
        <p className="mt-2 text-xs italic text-muted-foreground" data-testid="angle">
          <Link2 className="mr-1 inline size-3" aria-hidden />{c.angle}
        </p>
      )}
      <button
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className="mt-3 flex w-full items-center justify-between rounded-2xl border-2 border-dashed border-foreground/60 bg-card px-4 py-3 font-display text-sm font-bold hover:bg-accent/40"
      >
        <span className="flex items-center gap-2"><ScrollText className="size-4 text-primary" aria-hidden />Story &amp; mission</span>
        <ChevronDown className={`size-4 text-primary transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <div className="mt-2 space-y-2 rounded-2xl bg-muted/50 px-4 py-3 text-sm" data-testid="story">
          {loading && (
            <div role="status" aria-label="Writing the full mission" className="space-y-2">
              <p className="text-xs text-muted-foreground">Your guide is writing the full mission…</p>
              <div className="h-3 w-full animate-pulse rounded bg-muted" />
              <div className="h-3 w-5/6 animate-pulse rounded bg-muted" />
              <div className="h-3 w-2/3 animate-pulse rounded bg-muted" />
            </div>
          )}
          {error && (
            <p role="alert" className="text-xs text-destructive">
              {error} <button type="button" className="font-semibold underline" onClick={fetchDetails}>Try again</button>
            </p>
          )}
          {!loading && !ready && !error && !loadDetails && <p className="text-xs text-muted-foreground">The full mission is written when you open or accept the quest.</p>}
          {ready && (
            <>
              {/* scannable first (DECISIONS #101): the place's photo, the steps with icons; the story is one tap away */}
              {c.subquests && c.subquests.length > 0 && <StepList steps={c.subquests} phrases={c.step_phrases ?? []} />}
              {(c.lore || c.summary) && <Story text={c.lore || c.summary} />}
              {c.sources && c.sources.length > 0 && (
                <div data-testid="sources">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Sources</p>
                  <ul className="mt-1 space-y-0.5 text-xs">
                    {c.sources.map((s) => (
                      <li key={s.id}>
                        <span className="text-muted-foreground">[{s.id}] </span>
                        <a href={s.url} target="_blank" rel="noreferrer" className="text-primary underline-offset-2 hover:underline">{s.title}</a>
                        <span className="text-muted-foreground"> · {s.kind === "web" ? "web" : s.kind === "event" ? "event page" : "Wikipedia"}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {c.has_details && <p className="text-[11px] text-muted-foreground" data-testid="ai-written">
                Written by the AI guide{c.sources && c.sources.length ? " from the sources above" : ""}: details may be wrong, check locally.
              </p>}
            </>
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
  /** Accepted from this board: the card stays in place and the button reads "Accepted" (DECISIONS #98). */
  accepted?: boolean;
  onAccept: () => void;
  onDecline: () => void;
  onWhy?: () => void;
}

/** A board card: role label, Because/Testing badge, fit estimate (or an honest "no estimate"), Accept / Decline. */
export function QuestCard({ card, busy, accepted, onAccept, onDecline, onWhy, ...rest }: QuestCardProps) {
  const wild = card.role === "wildcard";
  return (
    <CardShell
      candidate={card.candidate}
      {...rest}
      headerAction={onWhy ? (
        <button type="button" onClick={onWhy} aria-label="Why this quest?" title="Why this quest?"
          className="shrink-0 rounded-full border-2 border-foreground bg-card p-2 text-foreground shadow-sticker-sm hover:bg-accent">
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
        {accepted ? (
          <Button variant="secondary" className="h-12 flex-1 rounded-2xl text-base" disabled data-testid="accepted">
            <Check aria-hidden /> Accepted
          </Button>
        ) : (
          <>
            <Button className="h-12 flex-1 rounded-2xl text-base" disabled={busy} onClick={onAccept}>
              <Check aria-hidden /> Accept Mission
            </Button>
            <Button variant="outline" className="h-12 rounded-2xl border-primary/25 px-5 text-base text-primary" disabled={busy} onClick={onDecline}>
              <X aria-hidden /> Decline
            </Button>
          </>
        )}
      </div>
    </CardShell>
  );
}
