import { useEffect, useRef, useState, type ReactNode } from "react";
import { Brain, Camera, Check, CheckCheck, ChevronDown, Circle, CircleCheck, Compass, List, Map, Loader2, Lock, Mic, Plus, RefreshCw, ScrollText, Send, ThumbsUp, Zap, Star, Trophy, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { QuestMap } from "@/components/quest-map";
import { FieldNotes } from "@/components/field-notes";
import type { MissionReflection } from "@/lib/passport-state";
import { QUEST_STORIES } from "@/lib/quest-stories";
import { ASSASSIN_EXTRAS, ASSASSIN_ID, EXTRA_ART_STYLE, LEATHER_ID, normalizeQuestState, REFRESH_DELAY_MS, TRIVIA_SUBQUEST, UFFIZI_ID, type LegacyQuestState, type Quest, type QuestAction, type QuestState } from "@/lib/quest-state";

type Props = {
  header: ReactNode | ((action?: ReactNode) => ReactNode);
  state: QuestState | LegacyQuestState;
  dispatch: (action: QuestAction) => void;
  mode: "discovery" | "active";
  setMode: (mode: "discovery" | "active") => void;
  onComplete?: (quest: Quest, reflection: MissionReflection) => void;
};

const AC_PROMPT = "I really like this game, add as many details as you can.";

function Tags({ tags }: { tags: string[] }) {
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {tags.map((t) => (
        <span key={t} className="rounded-full border border-primary/15 bg-primary/5 px-2.5 py-1 text-[10px] font-medium text-primary">{t}</span>
      ))}
    </div>
  );
}

function StorySection({ quest }: { quest: Quest }) {
  const [open, setOpen] = useState(false);
  const story = QUEST_STORIES[quest.id];
  if (!story) return null;
  return (
    <div className="mt-4 overflow-hidden rounded-2xl border border-border/60 bg-card/60">
      <Button variant="ghost" aria-expanded={open} aria-controls={`quest-story-${quest.id}`} onClick={() => setOpen((current) => !current)} className="h-auto w-full justify-between gap-3 whitespace-normal rounded-none p-4 text-left hover:bg-primary/5">
        <span className="flex items-center gap-2 text-sm font-semibold text-foreground"><ScrollText size={16} className="shrink-0 text-primary" />Story & Context</span>
        <ChevronDown size={16} className={`shrink-0 text-primary transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`} />
      </Button>
      {open && (
        <div id={`quest-story-${quest.id}`} className="px-4 pb-4">
          <p className="text-sm leading-relaxed text-muted-foreground">{story.story}</p>
          <ul className="mt-3 space-y-2">
            {quest.subquests.map((subquest) => {
              const detail = story.details?.[subquest];
              return detail ? (
                <li key={subquest} className="flex items-start gap-2 text-sm leading-relaxed text-muted-foreground">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/50" aria-hidden="true" />
                  <span><span className="font-medium text-foreground">{subquest}:</span> {detail}</span>
                </li>
              ) : null;
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

function CardShell({ quest, children, imageAction }: { quest: Quest; children: ReactNode; imageAction?: ReactNode }) {
  return (
    <article className="glass relative overflow-hidden rounded-3xl border border-border/60 shadow-soft">
      <div className="p-5">
        <h2 className={`text-xl font-semibold leading-tight text-foreground ${imageAction ? "pr-14" : ""}`}>{quest.title}</h2>
        <Tags tags={quest.tags} />
        <p className="mt-4 text-sm text-foreground"><span className="font-semibold">Main Mission:</span> {quest.main}</p>
        <StorySection quest={quest} />
        {children}
      </div>
      {imageAction}
    </article>
  );
}

function ActiveMissionCard({ accepted, checked, dispatch, onReflect, onObjectivesComplete }: { accepted: Quest; checked: string[]; dispatch: Props["dispatch"]; onReflect: (id: string) => void; onObjectivesComplete: (message: string) => void }) {
  const [loadingArt, setLoadingArt] = useState(false);
  const [genOpen, setGenOpen] = useState(false);
  const [genText, setGenText] = useState("");
  const [generating, setGenerating] = useState(false);
  const [trivia, setTrivia] = useState("");
  const triviaSolved = checked.includes(TRIVIA_SUBQUEST);
  const notified = useRef(false);
  const allChecked = accepted.subquests.every((subquest) => checked.includes(subquest));
  useEffect(() => {
    if (accepted.id !== "q2") return;
    if (allChecked && !notified.current) onObjectivesComplete("Quest Completed — Michelangelo Graffiti! Save your memory to Passport.");
    notified.current = allChecked;
  }, [accepted.id, allChecked, onObjectivesComplete]);
  const moreArt = () => {
    setLoadingArt(true);
    window.setTimeout(() => { dispatch({ type: "moreArt", id: accepted.id }); setLoadingArt(false); }, 1200);
  };
  const generate = () => {
    if (!genText.trim() || generating) return;
    setGenerating(true);
    window.setTimeout(() => { dispatch({ type: "moreAssassin", id: accepted.id }); setGenerating(false); setGenOpen(false); setGenText(""); }, 1500);
  };
  return (
        <CardShell quest={accepted} imageAction={<FieldNotes key={accepted.id} quest={accepted} />}>
          <p className="mt-5 text-[11px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">Subquests</p>
          <ul className="mt-2 divide-y divide-border">
            {accepted.subquests.map((s) =>
              s === TRIVIA_SUBQUEST ? (
                <li key={s} className="flex items-start gap-3 py-3">
                  {triviaSolved ? <CircleCheck size={20} className="mt-0.5 shrink-0 fill-primary text-primary-foreground" /> : <Lock size={20} className="mt-0.5 shrink-0 text-primary/60" />}
                  <div className="flex-1">
                    <p className="text-sm font-medium text-foreground">Who did Michelangelo carve? <span className="text-muted-foreground">(Hint: A debtor)</span></p>
                    <input value={triviaSolved ? (trivia || "A debtor") : trivia} onChange={(e) => { const answer = e.target.value; setTrivia(answer); if (answer.trim().toLowerCase().includes("debtor") && !triviaSolved) dispatch({ type: "toggle", id: accepted.id, subquest: TRIVIA_SUBQUEST }); }} disabled={triviaSolved} aria-label="Trivia answer" placeholder="Your answer…" className="mt-2 w-full rounded-xl border border-border bg-card px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40" />
                  </div>
                </li>
              ) : (
                <li key={s}>
                  <button type="button" role="checkbox" aria-checked={checked.includes(s)} onClick={() => dispatch({ type: "toggle", id: accepted.id, subquest: s })} className="flex w-full items-start gap-3 py-3 text-left">
                    {checked.includes(s) ? <CircleCheck size={20} className="mt-0.5 shrink-0 fill-primary text-primary-foreground" /> : <Circle size={20} className="mt-0.5 shrink-0 text-primary/50" />}
                    <span className={`text-sm leading-relaxed ${checked.includes(s) ? "text-muted-foreground line-through" : "text-foreground"}`}>{s}</span>
                  </button>
                </li>
              ),
            )}
          </ul>
          {accepted.id === UFFIZI_ID && !accepted.subquests.includes(EXTRA_ART_STYLE) && (
            <Button variant="outline" onClick={moreArt} disabled={loadingArt} className="mt-2 w-full rounded-xl border-primary/25 text-primary">
              {loadingArt ? <Loader2 className="animate-spin" /> : <Plus />}{loadingArt ? "Curating art styles…" : "Request More Art Styles"}
            </Button>
          )}
          {accepted.id === ASSASSIN_ID && !ASSASSIN_EXTRAS.some((extra) => accepted.subquests.includes(extra)) && (
            genOpen ? (
              <div className="mt-2 space-y-2">
                <div className="relative">
                  <input value={genText} onChange={(e) => setGenText(e.target.value)} onClick={() => !genText && setGenText(AC_PROMPT)} placeholder="What else do you want to do?" className="w-full rounded-xl border border-border bg-card py-3 pl-3 pr-12 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40" />
                  <button type="button" aria-label="Speak request" onClick={() => setGenText(AC_PROMPT)} className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full bg-primary text-primary-foreground"><Mic size={14} /></button>
                </div>
                <Button onClick={generate} disabled={generating || !genText.trim()} className="w-full rounded-xl">
                  {generating ? <Loader2 className="animate-spin" /> : <Send />}{generating ? "Generating subquests…" : "Submit"}
                </Button>
              </div>
            ) : (
              <Button variant="outline" onClick={() => setGenOpen(true)} className="mt-2 w-full rounded-xl border-primary/25 text-primary"><Plus />Generate More Subquests</Button>
            )
          )}
          <Button onClick={() => onReflect(accepted.id)} className="mt-5 h-12 w-full rounded-xl"><Trophy />Complete Mission</Button>
          <Button variant="outline" onClick={() => dispatch({ type: "abandon", id: accepted.id })} className="mt-2 h-12 w-full rounded-xl border-primary/25 text-primary"><X />Abandon Quest</Button>
        </CardShell>
  );
}

export function QuestsView({ header, state, dispatch, mode, setMode, onComplete }: Props) {
  const [toast, setToast] = useState<string | null>(null);
  const [whyOpen, setWhyOpen] = useState(false);
  const [reflectQuestId, setReflectQuestId] = useState<string | null>(null);
  const [rating, setRating] = useState(0);
  const [note, setNote] = useState("");
  const [photo, setPhoto] = useState(false);
  const [savePrefs, setSavePrefs] = useState(false);
  const [replanOpen, setReplanOpen] = useState(false);
  const [replanCustomOpen, setReplanCustomOpen] = useState(false);
  const [replanReason, setReplanReason] = useState("");
  const [refreshing, setRefreshing] = useState<string | null>(null);
  const [customOpen, setCustomOpen] = useState(false);
  const [customReason, setCustomReason] = useState("");
  const [discoveryView, setDiscoveryView] = useState<"list" | "map">("list");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const { activeQuests, checked, deck } = normalizeQuestState(state);
  const reflectionQuest = activeQuests.find((quest) => quest.id === reflectQuestId);
  const selectedActiveQuest = activeQuests.find((quest) => quest.id === selectedId);
  const selectedQuest = selectedActiveQuest ?? deck.find((quest) => quest.id === selectedId);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3000);
  };
  const decline = (id: string) => { setSelectedId(null); id === LEATHER_ID ? setWhyOpen(true) : dispatch({ type: "decline", id }); };
  const pickReason = (reason: string) => {
    setWhyOpen(false);
    if (reason === "Too expensive") {
      dispatch({ type: "decline", id: LEATHER_ID });
      showToast("Learned: Prefer budget-friendly options");
    }
  };
  const refreshBoard = (label: string) => {
    if (refreshing) return;
    setReplanOpen(false);
    setSelectedId(null);
    setRefreshing(label);
    window.setTimeout(() => { dispatch({ type: "refresh" }); setRefreshing(null); }, REFRESH_DELAY_MS);
  };
  const replanForRain = () => {
    if (refreshing) return;
    setReplanOpen(false);
    setSelectedId(null);
    setRefreshing("Finding rain-safe quests…");
    window.setTimeout(() => { dispatch({ type: "rain" }); setRefreshing(null); }, 1500);
  };
  const saveToPassport = () => {
    if (!reflectionQuest) return;
    onComplete?.(reflectionQuest, { note, rating, photoAdded: photo });
    const learn = savePrefs;
    setReflectQuestId(null); setRating(0); setNote(""); setPhoto(false); setSavePrefs(false);
    dispatch({ type: "complete", id: reflectionQuest.id });
    if (activeQuests.length === 1) setMode("discovery");
    if (learn) showToast("Learned: You highly rated historical true crime");
  };
  const questActions = (quest: Quest) => (
    <div className="mt-5 grid grid-cols-[1fr_auto] gap-2">
      <Button onClick={() => { dispatch({ type: "accept", id: quest.id }); setSelectedId(null); setMode("active"); }} className="h-12 rounded-xl text-sm"><Check />Accept Mission</Button>
      <Button variant="outline" onClick={() => decline(quest.id)} className="h-12 rounded-xl border-primary/25 text-primary"><X />Decline</Button>
    </div>
  );
  const viewToggle = mode === "discovery" ? (
    <Button variant="outline" size="icon" aria-label={discoveryView === "list" ? "Map View" : "List View"} title={discoveryView === "list" ? "Map View" : "List View"} onClick={() => { setDiscoveryView((view) => view === "list" ? "map" : "list"); setSelectedId(null); }} className="glass h-11 w-11 shrink-0 rounded-full border-primary/25 text-primary shadow-soft">{discoveryView === "list" ? <Map /> : <List />}</Button>
  ) : undefined;

  return (
    <div className="animate-in fade-in slide-in-from-bottom-2 duration-300">
      {toast && (
        <div role="status" className="glass animate-in slide-in-from-top-4 fade-in absolute inset-x-4 top-4 z-50 flex items-center gap-2 rounded-2xl border border-primary/30 px-4 py-3 text-sm font-medium text-primary shadow-soft">
          <Brain size={18} className="shrink-0" />{toast}
        </div>
      )}
      {typeof header === "function" ? header(viewToggle) : <div className="flex items-center justify-between gap-3">{header}{viewToggle}</div>}
      <div role="tablist" aria-label="Quest views" className="glass mb-6 grid grid-cols-2 gap-1 rounded-full border border-border/60 p-1 shadow-soft">
        {([["discovery", "Discovery", Compass], ["active", "Active Missions", CheckCheck]] as const).map(([id, label, Icon]) => (
          <Button key={id} role="tab" aria-selected={mode === id} variant="ghost" onClick={() => setMode(id)} className={`h-11 gap-1.5 rounded-full px-2 text-xs transition-all ${mode === id ? "bg-primary/10 text-primary hover:bg-primary/15" : "text-muted-foreground"}`}>
            <Icon />{label}{id === "active" && activeQuests.length > 0 && <span className="flex h-4 w-4 items-center justify-center rounded-full bg-primary text-[10px] text-primary-foreground">{activeQuests.length}</span>}
          </Button>
        ))}
      </div>

      {mode === "discovery" ? (
        <div className={discoveryView === "list" ? "space-y-5 pb-36" : ""}>
          {discoveryView === "map" ? (
            <QuestMap quests={deck} activeQuests={activeQuests} selectedId={selectedId} onSelect={setSelectedId} onClose={() => setSelectedId(null)} preview={selectedQuest ? <CardShell quest={selectedQuest}>{selectedActiveQuest ? (
              <Button onClick={() => { setSelectedId(null); setMode("active"); }} className="mt-5 h-12 w-full rounded-xl"><CheckCheck />View Mission Details</Button>
            ) : questActions(selectedQuest)}</CardShell> : null} />
          ) : <>
          {deck.map((q) => (
            <CardShell key={q.id} quest={q}>
              {questActions(q)}
            </CardShell>
          ))}
          {deck.length === 0 && <p className="py-10 text-center text-sm text-muted-foreground">Board cleared — refresh for new quests.</p>}
          </>}
          <div className="absolute inset-x-4 bottom-32 z-20 flex justify-center gap-2">
            <Button onClick={() => refreshBoard("Finding new quests…")} disabled={!!refreshing} className="h-11 rounded-full px-5 shadow-soft">{refreshing ? <Loader2 className="animate-spin" /> : <RefreshCw />}Refresh</Button>
            <Button variant="outline" disabled={!!refreshing} onClick={() => { setSelectedId(null); setReplanCustomOpen(false); setReplanReason(""); setReplanOpen(true); }} className="glass h-11 rounded-full border-primary/25 px-5 text-primary shadow-soft"><Zap />Replan</Button>
          </div>
          {refreshing && <div role="status" className="glass absolute inset-x-6 bottom-[240px] z-30 flex items-center justify-center gap-2 rounded-2xl border border-primary/20 p-3 text-xs text-primary shadow-soft"><Loader2 size={16} className="animate-spin motion-reduce:animate-none" />{refreshing}</div>}
        </div>
      ) : activeQuests.length > 0 ? (
        <div className="space-y-5 pb-8">
          {activeQuests.map((quest) => <ActiveMissionCard key={quest.id} accepted={quest} checked={checked[quest.id] ?? []} dispatch={dispatch} onReflect={setReflectQuestId} onObjectivesComplete={showToast} />)}
        </div>
      ) : (
        <div className="py-12 text-center" role="status">
          <Compass size={30} className="mx-auto text-primary/70" />
          <h2 className="mt-4 text-xl font-semibold text-foreground">No active missions yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">Your next Florence story is waiting in Discovery.</p>
          <Button variant="outline" onClick={() => setMode("discovery")} className="mt-5 rounded-xl border-primary/25 text-primary">Explore Discovery</Button>
        </div>
      )}

      {whyOpen && (
        <div className="absolute inset-0 z-40 flex items-end bg-foreground/20" onClick={() => setWhyOpen(false)}>
          <div role="dialog" aria-label="Why pass on this?" onClick={(e) => e.stopPropagation()} className="glass animate-in slide-in-from-bottom-8 w-full rounded-t-3xl border border-border/60 p-6 pb-10 shadow-soft">
            <h3 className="text-lg font-semibold text-foreground">Why pass on this?</h3>
            <div className="mt-4 flex flex-wrap gap-2">
              {["Too expensive", "Too far", "Not interested"].map((r) => (
                <button key={r} type="button" onClick={() => pickReason(r)} className="rounded-full border border-primary/25 bg-primary/10 px-4 py-2 text-sm font-medium text-primary hover:bg-primary/20">{r}</button>
              ))}
              <button type="button" onClick={() => setCustomOpen(true)} className="inline-flex items-center gap-1 rounded-full border border-dashed border-primary/40 px-4 py-2 text-sm font-medium text-primary hover:bg-primary/10"><Plus size={14} />Add custom reason</button>
            </div>
            {customOpen && (
              <div className="mt-3 flex gap-2">
                <input autoFocus value={customReason} onChange={(e) => setCustomReason(e.target.value)} placeholder="Tell us why…" aria-label="Custom reason" className="flex-1 rounded-xl border border-border bg-card px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40" />
                <Button disabled={!customReason.trim()} onClick={() => { dispatch({ type: "decline", id: LEATHER_ID }); setWhyOpen(false); setCustomOpen(false); setCustomReason(""); showToast("Noted: we'll adjust future quests"); }} className="rounded-xl"><Send /></Button>
              </div>
            )}
          </div>
        </div>
      )}

      {replanOpen && (
        <div className="absolute inset-0 z-40 flex items-end bg-foreground/20" onClick={() => setReplanOpen(false)}>
          <div role="dialog" aria-label="What's the situation?" onClick={(e) => e.stopPropagation()} className="glass animate-in slide-in-from-bottom-8 w-full rounded-t-3xl border border-border/60 p-6 pb-10 shadow-soft">
            <h3 className="text-lg font-semibold text-foreground">What's the situation?</h3>
            <div className="mt-4 flex flex-wrap gap-2">
              {([["🌧️", "Raining"], ["🔋", "Tired"], ["🛍️", "Want to Shop"]] as const).map(([e, r]) => (
                <Button key={r} variant="outline" type="button" onClick={() => (r === "Raining" ? replanForRain() : refreshBoard(`Replanning for ${r.toLowerCase()}…`))} className="rounded-full border border-primary/25 bg-primary/10 px-4 py-2 text-sm font-medium text-primary hover:bg-primary/20">{e} {r}</Button>
              ))}
              {replanCustomOpen ? (
                <form className="flex w-full min-w-0 gap-2" onSubmit={(event) => { event.preventDefault(); if (replanReason.trim()) refreshBoard(`Replanning for ${replanReason.trim()}…`); }}>
                  <input autoFocus aria-label="Another replan reason" placeholder="What has changed?" value={replanReason} onChange={(event) => setReplanReason(event.target.value)} className="min-w-0 flex-1 rounded-xl border border-border bg-card px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40" />
                  <Button type="submit" size="icon" disabled={!replanReason.trim()} aria-label="Replan with another reason" className="shrink-0 rounded-xl"><Send /></Button>
                </form>
              ) : <Button variant="outline" onClick={() => setReplanCustomOpen(true)} className="rounded-full border-dashed border-primary/40 text-primary"><Plus size={14} />Add another reason...</Button>}
            </div>
          </div>
        </div>
      )}

      {reflectionQuest && (
        <div className="absolute inset-0 z-40 flex items-center justify-center bg-foreground/20 p-6">
          <div role="dialog" aria-label="Mission Accomplished!" className="glass animate-in zoom-in-95 fade-in w-full rounded-3xl border border-border/60 p-6 shadow-soft">
            <Trophy size={28} className="mx-auto text-primary" />
            <h3 className="mt-2 text-center text-xl font-semibold text-foreground">Mission Accomplished!</h3>
            <div className="mt-4 flex justify-center gap-1">
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} type="button" aria-label={`${n} stars`} onClick={() => setRating(n)}>
                  <Star size={28} className={n <= rating ? "fill-primary text-primary" : "text-primary/30"} />
                </button>
              ))}
            </div>
            <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} placeholder="Add a personal note for your Passport..." className="mt-4 w-full resize-none rounded-2xl border border-border bg-card p-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary/40" />
            <Button variant="outline" onClick={() => setPhoto(true)} className="mt-2 w-full rounded-xl border-primary/25 text-primary"><Camera />{photo ? "Photo added" : "Add Photo"}</Button>
            <Button variant="outline" role="switch" aria-checked={savePrefs} onClick={() => setSavePrefs((v) => !v)} className={`mt-2 w-full rounded-xl border-primary/25 ${savePrefs ? "bg-primary/10 text-primary hover:bg-primary/15" : "text-muted-foreground"}`}><ThumbsUp className={savePrefs ? "fill-primary/30" : ""} />Save to my preferences{savePrefs && <Check />}</Button>
            <Button onClick={saveToPassport} className="mt-3 h-12 w-full rounded-xl">Save to Passport</Button>
          </div>
        </div>
      )}
    </div>
  );
}
