import { Check, ListChecks, Map as MapIcon, RefreshCw, Zap, Compass, List } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/layout/Header";
import { useToast } from "@/components/Toast";
import { ActiveMissionCard } from "@/components/quests/ActiveMissionCard";
import { AnchorPicker } from "@/components/quests/AnchorPicker";
import { CompleteDialog, type Reflection } from "@/components/quests/CompleteDialog";
import { ConstraintBar } from "@/components/quests/ConstraintBar";
import { FieldNotesDrawer } from "@/components/quests/FieldNotesDrawer";
import { QuestCard } from "@/components/quests/QuestCard";
import { QuestMap } from "@/components/quests/QuestMap";
import { WhySheet } from "@/components/quests/WhySheet";
import { ReasonSheet } from "@/components/quests/ReasonSheet";
import { ReplanSheet } from "@/components/quests/ReplanSheet";
import { Button } from "@/components/ui/button";
import { cityLabel } from "@/lib/format";
import {
  useAbandon, useAppState, useComplete, useDetails, useFeedback, useRefreshBoard, useSettings, useUndo,
} from "@/lib/queries";
import type { Candidate, ReasonChoice, StateView } from "@/lib/types";

type Mode = "discovery" | "active";

export function QuestsPage() {
  const { data: state, error } = useAppState();
  if (error && !state) return <ErrorBox message={error.message} />;
  if (!state) return <p className="px-6 pt-10 text-sm text-muted-foreground">Loading your field guide…</p>;
  return <QuestsView state={state} />;
}

export function ErrorBox({ message }: { message: string }) {
  return <p role="alert" className="m-6 rounded-2xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">{message}</p>;
}

function QuestsView({ state }: { state: StateView }) {
  const [mode, setMode] = useState<Mode>("discovery");
  const [view, setView] = useState<"list" | "map">("list");
  const [declining, setDeclining] = useState<string | null>(null);
  const [abandoning, setAbandoning] = useState<string | null>(null);
  const [completing, setCompleting] = useState<string | null>(null);
  const [notesFor, setNotesFor] = useState<string | null>(null);
  const [replan, setReplan] = useState(false);
  const [anchorOpen, setAnchorOpen] = useState(false);
  const [selected, setSelected] = useState<{ id: string; kind: "discovery" | "active" } | null>(null);
  const [whyId, setWhyId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const toast = useToast();
  const feedback = useFeedback();
  const settings = useSettings();
  const undo = useUndo();
  const complete = useComplete();
  const abandon = useAbandon();
  const refresh = useRefreshBoard();
  const details = useDetails();
  const booted = useRef(false);

  const { trip, profile } = state;
  const names = Object.fromEntries(Object.values(trip.bubbles).map((b) => [b.id, b.name]));
  const styles = state.bubble_styles;
  const hasBoard = state.board_meta?.board_id != null;
  const accepted = new Set(state.board_accepted ?? []);

  // The first board is generated on first visit (the backend caches it afterwards).
  useEffect(() => {
    if (!hasBoard && !booted.current) {
      booted.current = true;
      refresh.mutate(false, { onError: (e) => setMessage(e.message) });
    }
  }, [hasBoard, refresh]);

  const undoToast = (text: string) => toast.show({ text, actionLabel: "Undo", onAction: () => undo.mutate() });
  const fail = (e: Error) => setMessage(e.message);
  const find = (id: string | null): Candidate | null =>
    (id && (state.board.find((c) => c.candidate.quest_id === id)?.candidate ?? state.active_missions.find((m) => m.quest_id === id))) || null;

  function decline(id: string, c: ReasonChoice) {
    setDeclining(null);
    feedback.mutate({ id, kind: "decline", reason: c.reason, custom_text: c.custom_text }, { onSuccess: () => undoToast("Declined"), onError: fail });
  }
  function accept(id: string) {
    setSelected(null);
    // stay on Discovery: the card stays in place and reads "Accepted" (DECISIONS #98)
    feedback.mutate({ id, kind: "accept" }, { onSuccess: () => undoToast("Mission accepted · see Active Missions"), onError: fail });
  }
  function doRefresh() {
    setMessage(null);
    refresh.mutate(true, { onError: fail });
  }
  function submitComplete(id: string, r: Reflection) {
    complete.mutate({ id, stars: r.stars, note: r.note, save_pref: r.save_pref, pin: r.pin }, {
      onSuccess: () => { setCompleting(null); toast.show({ text: "Saved to your Passport" }); },
      onError: fail,
    });
  }
  function setAnchor(lat: number, lng: number, label: string) {
    settings.mutate({ anchor: { lat, lng, label } }, { onError: fail });
    setAnchorOpen(false);
  }

  const selectedCand = selected ? find(selected.id) : null;
  const action = (
    <button type="button" aria-label={view === "list" ? "Show map" : "Show list"} onClick={() => setView(view === "list" ? "map" : "list")}
      className="rounded-full border-2 border-foreground bg-card shadow-sticker-sm hover:bg-accent p-3 text-primary">
      {view === "list" ? <MapIcon className="size-5" aria-hidden /> : <List className="size-5" aria-hidden />}
    </button>
  );

  return (
    <>
      <Header eyebrow={`${cityLabel(trip.city)} · Field Guide`} title={`${cityLabel(trip.city)} Field Guide`} action={mode === "discovery" ? action : undefined} />
      {state.llm_mock && (
        <p className="mx-6 mb-2 inline-block rounded-full bg-muted px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground" data-testid="mock-badge">
          Mock mode · simulated AI, no API call
        </p>
      )}
      <div role="tablist" aria-label="Quest mode" className="glass shadow-soft mx-6 mb-3 flex rounded-full border border-border/60 p-1">
        {([["discovery", "Discovery", Compass], ["active", "Active Missions", ListChecks]] as const).map(([id, label, Icon]) => (
          <button key={id} type="button" role="tab" aria-selected={mode === id} onClick={() => setMode(id)}
            className={`flex flex-1 items-center justify-center gap-2 rounded-full py-2.5 text-sm font-medium ${mode === id ? "bg-primary/10 text-primary" : "text-muted-foreground"}`}>
            <Icon className="size-4" aria-hidden /> {label}
            {id === "active" && state.active_missions.length > 0 && (
              <span className="grid size-5 place-items-center rounded-full bg-primary text-[11px] text-primary-foreground">{state.active_missions.length}</span>
            )}
          </button>
        ))}
      </div>
      <ConstraintBar trip={trip} onAnchor={() => setAnchorOpen(true)}
        onRemove={(t) => settings.mutate({ remove_constraint: t }, { onError: fail })} />
      {message && <p role="alert" className="mx-6 mb-3 rounded-2xl border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{message}</p>}
      {state.board_meta?.note ? <p className="mx-6 mb-3 text-sm text-muted-foreground">{String(state.board_meta.note)}</p> : null}
      {state.board_hint && mode === "discovery" && (
        <p className="mx-6 mb-3 rounded-3xl border border-dashed border-primary/40 bg-primary/5 p-5 text-sm" data-testid="blank-trip-hint">
          {state.board_hint} Open the <strong>Trip DNA</strong> tab to add a few.
        </p>
      )}

      {mode === "discovery" ? (
        view === "map" ? (
          <>
            <QuestMap discovery={state.board.filter((c) => !accepted.has(c.candidate.quest_id)).map((c) => c.candidate)} active={state.active_missions} anchor={trip.anchor} center={state.city_center}
              selectedId={selected?.id ?? null} onSelect={(id, kind) => setSelected({ id, kind })}
              onPickAnchor={(lat, lng) => setAnchor(lat, lng, "Dropped pin")} />
            {selectedCand && selected && (
              <div className="mx-6 mt-3">
                {selected.kind === "discovery" ? (
                  <QuestCard card={state.board.find((c) => c.candidate.quest_id === selected.id)!} bubbleNames={names} bubbleStyles={styles}
                    anchorLabel={trip.anchor?.label} busy={feedback.isPending} accepted={accepted.has(selected.id)} onWhy={() => setWhyId(selected.id)}
                    loadDetails={() => details.mutateAsync(selected.id)}
                    onAccept={() => accept(selected.id)} onDecline={() => { setDeclining(selected.id); setSelected(null); }} />
                ) : (
                  <Button className="h-12 w-full rounded-2xl" onClick={() => { setMode("active"); setSelected(null); }}><Check aria-hidden /> View Mission Details</Button>
                )}
              </div>
            )}
          </>
        ) : (
          <div className="space-y-4 px-6 pb-32">
            {state.board.map((card) => (
              <QuestCard key={card.candidate.quest_id} card={card} bubbleNames={names} bubbleStyles={styles}
                anchorLabel={trip.anchor?.label} busy={feedback.isPending} accepted={accepted.has(card.candidate.quest_id)}
                onSetAnchor={() => setAnchorOpen(true)}
                onWhy={() => setWhyId(card.candidate.quest_id)} loadDetails={() => details.mutateAsync(card.candidate.quest_id)}
                onAccept={() => accept(card.candidate.quest_id)} onDecline={() => setDeclining(card.candidate.quest_id)} />
            ))}
            {state.board.length === 0 && !state.board_hint && (
              <p className="rounded-3xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
                {refresh.isPending ? "Your guide is writing quests…" : "Board cleared — refresh for new quests."}
              </p>
            )}
          </div>
        )
      ) : (
        <div className="space-y-4 px-6 pb-32">
          {state.active_missions.map((m) => (
            <ActiveMissionCard key={m.quest_id} candidate={m} bubbleNames={names} bubbleStyles={styles} anchorLabel={trip.anchor?.label}
              tripId={trip.trip_id} proofs={trip.proofs ?? []} startedAt={trip.mission_started?.[m.quest_id]} onError={fail}
              loadDetails={() => details.mutateAsync(m.quest_id)}
              onComplete={() => setCompleting(m.quest_id)} onAbandon={() => setAbandoning(m.quest_id)} onNotes={() => setNotesFor(m.quest_id)} />
          ))}
          {state.active_missions.length === 0 && (
            <div className="rounded-3xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              <p>No active missions yet.</p>
              <Button variant="outline" className="mt-3 rounded-2xl" onClick={() => setMode("discovery")}>Explore Discovery</Button>
            </div>
          )}
        </div>
      )}

      {mode === "discovery" && (
        <div className="pointer-events-none absolute inset-x-0 bottom-24 z-20 flex justify-center gap-3">
          <Button className="pointer-events-auto h-12 rounded-full px-6 shadow-lg" disabled={refresh.isPending} onClick={doRefresh}>
            <RefreshCw className={refresh.isPending ? "animate-spin" : ""} aria-hidden /> Refresh
          </Button>
          <Button variant="outline" className="pointer-events-auto h-12 rounded-full bg-card px-6 text-primary shadow-lg" onClick={() => setReplan(true)}>
            <Zap aria-hidden /> Replan
          </Button>
        </div>
      )}

      <ReasonSheet open={declining != null} mode="decline" library={profile.constraint_library} onOpenChange={(o) => !o && setDeclining(null)}
        onSubmit={(c) => declining && decline(declining, c)} />
      <ReasonSheet open={abandoning != null} mode="abandon" library={profile.constraint_library} onOpenChange={(o) => !o && setAbandoning(null)}
        onSubmit={(c) => {
          const id = abandoning;
          setAbandoning(null);
          if (id) abandon.mutate({ id, reason: c.reason, custom_text: c.custom_text }, { onSuccess: () => undoToast("Quest abandoned"), onError: fail });
        }} />
      <ReplanSheet open={replan} trip={trip} library={profile.constraint_library} onOpenChange={setReplan}
        onToggle={(text, on) => settings.mutate(on ? { add_constraint: text } : { remove_constraint: text }, { onError: fail })}
        onMobility={(m) => settings.mutate({ mobility: m }, { onError: fail })}
        onApply={() => { setReplan(false); doRefresh(); }} />
      <AnchorPicker open={anchorOpen} landmarks={state.landmarks} anchor={trip.anchor} onOpenChange={setAnchorOpen}
        onPick={(a) => { settings.mutate({ anchor: a }, { onError: fail }); setAnchorOpen(false); }} />
      <CompleteDialog key={completing ?? "none"} open={completing != null} title={find(completing)?.title ?? ""} busy={complete.isPending}
        onOpenChange={(o) => !o && setCompleting(null)} onSubmit={(r) => completing && submitComplete(completing, r)} />
      <WhySheet card={state.board.find((c) => c.candidate.quest_id === whyId) ?? null} trip={trip} names={names}
        audit={((state.board_meta?.audit as Record<string, unknown>[] | undefined) ?? []).find((a) => a.quest_id === whyId && a.status === "kept")}
        learner={String(state.board_meta?.learner ?? trip.learner)} onOpenChange={(o) => !o && setWhyId(null)} />
      <FieldNotesDrawer candidate={find(notesFor)} extraNotes={notesFor ? state.extra_notes[notesFor] ?? [] : []}
        onOpenChange={(o) => !o && setNotesFor(null)} />
    </>
  );
}
