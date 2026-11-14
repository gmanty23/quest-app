import { createFileRoute } from "@tanstack/react-router";
import { useReducer, useState, type CSSProperties, type ReactNode } from "react";
import { Map, BookOpen, User, Sparkles, Mic, Loader2, X, Plus, ChevronRight, Coffee, Waves } from "lucide-react";
import aliceAvatar from "@/assets/alice-avatar.png.asset.json";
import { Button } from "@/components/ui/button";
import { INITIAL_DNA_PILLS, VOICE_INTERESTS, VOICE_TRANSCRIPT } from "@/lib/trip-dna";
import { QuestsView } from "@/components/quests-view";
import { PassportView, Stamp } from "@/components/passport-view";
import { appendCompletedMission, initialCompletedMissions, pinnedMissions, togglePinned, type CompletedMission } from "@/lib/passport-state";
import { initialQuestState, questReducer } from "@/lib/quest-state";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Wayfarer — Florence Field Guide" },
      { name: "description", content: "Premium cultural immersion travel in Florence, Italy." },
      { property: "og:title", content: "Wayfarer — Florence Field Guide" },
      { property: "og:description", content: "Premium cultural immersion travel in Florence, Italy." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Index,
});

type Tab = "quests" | "passport" | "dna";

const tabs = [
  { id: "quests" as Tab, label: "Quests", icon: Map },
  { id: "passport" as Tab, label: "Passport", icon: BookOpen },
  { id: "dna" as Tab, label: "Trip DNA", icon: User },
];

function Header({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  return (
    <header className="pt-14 pb-6">
      <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">{eyebrow}</p>
      <div className="mt-2 flex items-center justify-between gap-3">
        <h1 className={`${action ? "text-3xl" : "text-4xl"} min-w-0 font-semibold leading-tight text-foreground`}>{title}</h1>
        {action}
      </div>
    </header>
  );
}

const socialLevels = [
  { value: 1, label: "Observer" },
  { value: 2, label: "Explorer" },
  { value: 3, label: "Connector" },
] as const;

// Past trips are visual-only loadout buttons for now — no wiring to Trip DNA state.
const pastTrips = [
  { city: "Kyoto", vibe: "Temples, tea houses & quiet gardens", icon: Coffee },
  { city: "A Coruña", vibe: "Atlantic coast, glass galleries & seafood", icon: Waves },
] as const;

function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <h2 className="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">{children}</h2>
  );
}

function TripDNAView({ pinned }: { pinned: CompletedMission[] }) {
  const [battery, setBattery] = useState(1);
  const [pills, setPills] = useState<string[]>(INITIAL_DNA_PILLS);
  const [note, setNote] = useState("");
  const [recording, setRecording] = useState(false);
  const [synthesizing, setSynthesizing] = useState(false);

  const activeLevel = socialLevels[battery - 1] ?? socialLevels[0];
  const progress = ((battery - 1) / (socialLevels.length - 1)) * 100;

  const simulateVoice = () => {
    if (recording) return;
    setRecording(true);
    window.setTimeout(() => {
      setRecording(false);
      setNote(
        VOICE_TRANSCRIPT,
      );
    }, 2000);
  };

  const updateDNA = () => {
    if (synthesizing) return;
    setSynthesizing(true);
    window.setTimeout(() => {
      setSynthesizing(false);
      setPills((current) =>
        Array.from(new Set([...current, ...VOICE_INTERESTS])),
      );
      setNote("");
    }, 1500);
  };

  const removePill = (pill: string) => setPills((current) => current.filter((item) => item !== pill));

  return (
    <div className="animate-in fade-in slide-in-from-bottom-2 duration-300 space-y-8">
      <header className="pt-14 pb-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">Trip DNA</p>
        <div className="mt-3 flex items-center gap-4">
          <img
            src={aliceAvatar.url}
            alt="Alex M.'s avatar — an illustrated duck peering through a camera viewfinder"
            className="h-14 w-14 shrink-0 rounded-full border border-primary/25 object-cover shadow-soft"
          />
          <div>
            <h1 className="text-3xl font-semibold leading-tight tracking-tight text-foreground">Traveler Profile</h1>
            <p className="mt-1 text-sm text-muted-foreground">Alex M. · Florence, Day 1</p>
          </div>
        </div>
      </header>

      <section className="glass rounded-3xl border border-border/60 p-5 shadow-soft">
        <div className="flex items-center gap-2 text-primary">
          <Sparkles size={15} />
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em]">Your Archetype</p>
        </div>
        <h2 className="mt-2 text-xl font-semibold text-foreground">Cultural Adventurer</h2>
        <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
          Curious about the buildings, games, and people that bring a city to life. You follow local stories, share a conversation, and take the quieter path.
        </p>
      </section>

      <section>
        <SectionTitle>Traveler Showcase (Pinned)</SectionTitle>
        {pinned.length > 0 ? (
          <div className="scrollbar-hide -mx-6 flex gap-5 overflow-x-auto px-6 pb-2 pt-1">
            {pinned.map((entry) => (
              <div key={entry.id} className="flex w-24 shrink-0 flex-col items-center gap-2">
                <Stamp entry={entry} size="small" />
                <span className="w-full text-center text-[11px] font-semibold leading-snug text-foreground">{entry.title}</span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs italic text-muted-foreground/70">No pinned memories yet — pin a stamp from your Active Journal.</p>
        )}
      </section>

      <section>
        <SectionTitle>Today's Social Battery</SectionTitle>
        <div className="rounded-3xl border border-border bg-card px-5 pb-4 pt-7 shadow-soft">
          <input
            type="range"
            min="1"
            max="3"
            step="1"
            value={battery}
            onChange={(e) => setBattery(Number(e.target.value))}
            aria-label="Today's social battery"
            aria-valuetext={activeLevel.label}
            className="dna-slider w-full"
            style={{ "--dna-progress": `${progress}%` } as CSSProperties}
          />
          <div className="mt-3 flex justify-between">
            {socialLevels.map((level) => (
              <Button
                variant="ghost"
                key={level.value}
                type="button"
                onClick={() => setBattery(level.value)}
                className={`h-auto px-0 py-0 text-[11px] font-semibold transition-colors ${battery === level.value ? "text-primary" : "text-muted-foreground/70 hover:text-foreground"}`}
              >
                {level.label}
              </Button>
            ))}
          </div>
        </div>
      </section>

      <section>
        <SectionTitle>Active Loadout: Florence</SectionTitle>
        <div className="flex flex-wrap gap-2">
          {pills.map((pill) => (
            <span
              key={pill}
              className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-primary/10 py-1.5 pl-3.5 pr-2 text-xs font-medium text-primary"
            >
              {pill}
              <Button
                variant="ghost"
                size="icon"
                type="button"
                onClick={() => removePill(pill)}
                aria-label={`Remove ${pill}`}
                className="flex h-4 w-4 items-center justify-center rounded-full p-0 text-primary/60 transition-colors hover:bg-primary/25 hover:text-primary [&_svg]:size-[11px]"
              >
                <X size={11} strokeWidth={2.5} />
              </Button>
            </span>
          ))}
          {pills.length === 0 && (
            <p className="text-xs italic text-muted-foreground/70">No active preferences — your guide will improvise.</p>
          )}
        </div>
        <div className="relative mt-4">
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={3}
            placeholder="Tell your AI guide what you want to focus on..."
            className="w-full resize-none rounded-2xl border border-border bg-card p-4 pr-14 text-sm text-foreground placeholder:text-muted-foreground/70 focus:outline-none focus:ring-2 focus:ring-primary/40"
          />
          <Button
            size="icon"
            onClick={simulateVoice}
            aria-label="Record voice note"
            className={`absolute right-3 top-3 flex h-9 w-9 items-center justify-center rounded-full transition-all duration-300 ${recording ? "animate-pulse bg-destructive text-destructive-foreground" : "bg-primary text-primary-foreground shadow-soft hover:scale-105"}`}
          >
            <Mic size={16} />
          </Button>
        </div>
        <Button
          onClick={updateDNA}
          disabled={synthesizing}
          className="mt-3 flex w-full items-center justify-center gap-2 rounded-2xl bg-primary py-3.5 text-sm font-semibold text-primary-foreground shadow-soft transition-transform active:scale-[0.98] disabled:opacity-70"
        >
          {synthesizing ? (
            <>
              <Loader2 size={16} className="animate-spin" /> Synthesizing your DNA…
            </>
          ) : (
            <>✨ Update DNA</>
          )}
        </Button>
      </section>

      <section>
        <Button
          type="button"
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-primary px-6 py-4 text-sm font-semibold text-primary-foreground shadow-soft transition-all hover:brightness-105 active:scale-[0.98]"
        >
          <Plus size={16} strokeWidth={2.5} /> Create New Trip
        </Button>
      </section>

      <section>
        <SectionTitle>Past Trip Loadouts</SectionTitle>
        <div className="space-y-3">
          {pastTrips.map((trip) => (
            <Button
              key={trip.city}
              type="button"
              aria-label={`Load ${trip.city} trip DNA`}
              variant="outline"
              className="glass flex h-auto w-full items-center gap-3.5 whitespace-normal rounded-2xl border border-border/60 p-4 text-left shadow-soft transition-all hover:border-primary/30 active:scale-[0.98]"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-primary/25 bg-primary/10 text-primary">
                <trip.icon size={17} strokeWidth={2} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold text-foreground">{trip.city}</span>
                <span className="mt-0.5 block text-xs text-muted-foreground">{trip.vibe}</span>
              </span>
              <span className="flex shrink-0 items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-primary/70">
                Load <ChevronRight size={13} strokeWidth={2.5} />
              </span>
            </Button>
          ))}
        </div>
      </section>
    </div>
  );
}

function Index() {
  const [tab, setTab] = useState<Tab>("quests");
  const [questState, dispatch] = useReducer(questReducer, initialQuestState);
  const [completedMissions, setCompletedMissions] = useState(initialCompletedMissions);
  const [questMode, setQuestMode] = useState<"discovery" | "active">("discovery");
  return (
    <div className="min-h-screen bg-muted/60">
      <div className="relative mx-auto h-screen max-w-md overflow-hidden border-x border-border bg-background shadow-2xl">
        <main key={tab} className={`${tab === "quests" ? "h-[calc(100%-112px)] pb-8" : "h-full pb-48"} overflow-y-auto px-6`}>
          {tab === "quests" && <QuestsView header={(action) => <Header eyebrow="Firenze · Toscana" title="Florence Field Guide" action={action} />} state={questState} dispatch={dispatch} mode={questMode} setMode={setQuestMode} onComplete={(quest, reflection) => setCompletedMissions((entries) => appendCompletedMission(entries, quest, reflection))} />}
          {tab === "passport" && <PassportView completedMissions={completedMissions} onTogglePin={(id) => setCompletedMissions((entries) => togglePinned(entries, id))} />}
          {tab === "dna" && <TripDNAView pinned={pinnedMissions(completedMissions)} />}
        </main>
        <nav className="glass absolute inset-x-4 bottom-4 grid grid-cols-3 rounded-3xl border border-border/60 p-2 shadow-soft">
          {tabs.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <Button
                variant="ghost"
                key={id}
                onClick={() => setTab(id)}
                aria-current={active ? "page" : undefined}
                className={`flex h-auto flex-col items-center gap-1 rounded-2xl py-2 text-[11px] font-medium transition-all [&_svg]:size-[22px] ${active ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground"}`}
              >
                <Icon size={22} strokeWidth={active ? 2.25 : 1.75} />
                {label}
              </Button>
            );
          })}
        </nav>
      </div>
    </div>
  );
}
