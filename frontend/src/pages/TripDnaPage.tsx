import { Mic, Pencil, Sparkles, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/layout/Header";
import { Stamp } from "@/components/passport/Stamp";
import { ArchetypeCard } from "@/components/dna/ArchetypeCard";
import { BatterySlider } from "@/components/dna/BatterySlider";
import { MobilitySlider } from "@/components/dna/MobilitySlider";
import { BubblePills } from "@/components/dna/BubblePills";
import { BubbleInfoSheet } from "@/components/dna/BubbleInfoSheet";
import { TripList } from "@/components/dna/TripList";
import { useToast } from "@/components/Toast";
import { Button } from "@/components/ui/button";
import { cityLabel, initials, safeStorage } from "@/lib/format";
import { useSpeechInput } from "@/lib/speech";
import { stateKey, useAppState, useArchetype, useBubbleAction, useDnaText, useSettings, useTrip, useUndo } from "@/lib/queries";
import type { Bubble } from "@/lib/types";
import { useQueryClient } from "@tanstack/react-query";
import { ErrorBox } from "./QuestsPage";

const SEEN_KEY = "dna:lastSeen";

function readSeen(): string {
  try {
    return safeStorage()?.getItem(SEEN_KEY) ?? "";
  } catch {
    return "";
  }
}

export function TripDnaPage() {
  const { data: state, error } = useAppState();
  const qc = useQueryClient();
  const toast = useToast();
  const settings = useSettings();
  const bubble = useBubbleAction();
  const trip = useTrip();
  const dna = useDnaText();
  const archetype = useArchetype();
  const undo = useUndo();
  const [text, setText] = useState("");
  const voice = useSpeechInput(setText); // dictation fills the box; the user reviews it and presses Update DNA
  const [editingName, setEditingName] = useState(false);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [infoId, setInfoId] = useState<string | null>(null);
  const lastSeen = useRef(readSeen());

  // Coming back to this tab: pick up bubbles the guide suggested in the background, then mark everything as seen.
  useEffect(() => {
    qc.invalidateQueries({ queryKey: stateKey });
    return () => {
      try {
        safeStorage()?.setItem(SEEN_KEY, new Date().toISOString());
      } catch {
        /* ignore */
      }
    };
  }, [qc]);

  if (error && !state) return <ErrorBox message={error.message} />;
  if (!state) return <p className="px-6 pt-10 text-sm text-muted-foreground">Loading your profile…</p>;

  const { profile, trip: t } = state;
  const fail = (e: Error) => setMsg(e.message);
  const bubbles = Object.values(t.bubbles);
  const isNew = (b: Bubble) => !!b.created_at && !!lastSeen.current && b.created_at > lastSeen.current;
  const pinned = profile.stamps.filter((s) => s.pinned);

  function submitText(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    voice.stop();
    setMsg(null);
    dna.mutate(text.trim(), {
      onSuccess: (r) => {
        setText("");
        const parts = [
          r.added.length ? `Added: ${r.added.join(", ")}` : "",
          r.merged.length ? `Updated: ${r.merged.join(", ")}` : "",
          r.avoided.length ? `Avoiding: ${r.avoided.join(", ")}` : "",
        ].filter(Boolean);
        toast.show({ text: parts.join(" · ") || "Nothing new found in that text." });
      },
      onError: fail,
    });
  }

  return (
    <>
      <Header eyebrow="Trip DNA" title="Traveler Profile" />
      <div className="space-y-6 px-6 pb-8">
        {msg && <ErrorBox message={msg} />}
        <div className="flex items-center gap-4">
          <div className="grid size-16 shrink-0 place-items-center rounded-full bg-primary/15 text-xl font-semibold text-primary" aria-hidden>{initials(profile.display_name)}</div>
          <div>
            {editingName ? (
              <form onSubmit={(e) => { e.preventDefault(); if (name.trim()) settings.mutate({ display_name: name.trim() }, { onError: fail }); setEditingName(false); }}>
                <input autoFocus value={name} onChange={(e) => setName(e.target.value)} aria-label="Your name" className="h-9 rounded-xl border border-border bg-background px-3 text-sm" />
              </form>
            ) : (
              <p className="flex items-center gap-2 text-lg font-semibold">
                {profile.display_name}
                <button type="button" aria-label="Edit your name" onClick={() => { setName(profile.display_name); setEditingName(true); }} className="text-muted-foreground"><Pencil className="size-3.5" aria-hidden /></button>
              </p>
            )}
            <p className="text-sm text-muted-foreground">{t.name || cityLabel(t.city)} · {cityLabel(t.city)}</p>
          </div>
        </div>

        <ArchetypeCard trip={t} busy={archetype.isPending} onRefresh={() => archetype.mutate(undefined, { onError: fail })} />

        <section aria-label="Traveler showcase">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Traveler showcase (pinned)</p>
          {pinned.length === 0 ? (
            <p className="text-sm text-muted-foreground">Pin a stamp in your Passport to show it here.</p>
          ) : (
            <ul className="scrollbar-hide flex gap-4 overflow-x-auto pb-2">
              {pinned.map((s) => (
                <li key={s.quest_id} className="flex w-24 shrink-0 flex-col items-center gap-1 text-center text-xs font-medium">
                  <Stamp stamp={s} styles={state.bubble_styles} size="small" /> {s.title}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-label="Today's social battery">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Today's social battery</p>
          <BatterySlider value={t.social_battery} onChange={(v) => settings.mutate({ battery: v }, { onError: fail })} />
        </section>

        <section aria-label="How far will you go?">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">How far will you go?</p>
          <MobilitySlider value={t.mobility} hasAnchor={t.anchor != null} onChange={(v) => settings.mutate({ mobility: v }, { onError: fail })} />
        </section>

        <section aria-label="Interests">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Active loadout: {cityLabel(t.city)}</p>
          <BubblePills bubbles={bubbles} themes={state.themes} styles={state.bubble_styles} isNew={isNew} onInfo={setInfoId}
            onAction={(id, action) => bubble.mutate({ id, action }, {
              onError: fail,
              onSuccess: () => {
                if (action === "drop") toast.show({ text: `Dropped ${t.bubbles[id]?.name ?? "interest"} from this trip`, actionLabel: "Undo", onAction: () => undo.mutate() });
              },
            })} />
        </section>

        <form onSubmit={submitText} className="space-y-3">
          <div className="relative">
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} aria-label="Tell your AI guide what you want to focus on"
              placeholder={voice.listening ? "Listening… say what you're into" : "Tell your AI guide what you want to focus on…"}
              className={`w-full resize-none rounded-3xl border border-border bg-background px-5 py-4 text-sm outline-none focus:ring-2 focus:ring-primary/30 ${voice.supported ? "pr-16" : ""}`} />
            {voice.supported && (
              <button type="button" onClick={() => (voice.listening ? voice.stop() : voice.start(text))}
                aria-label={voice.listening ? "Stop voice input" : "Speak instead of typing"} aria-pressed={voice.listening}
                className={`absolute bottom-3 right-3 grid size-10 place-items-center rounded-full transition ${voice.listening ? "animate-pulse bg-primary text-primary-foreground" : "bg-primary/10 text-primary hover:bg-primary/20"}`}>
                {voice.listening ? <Square className="size-4" aria-hidden /> : <Mic className="size-5" aria-hidden />}
              </button>
            )}
          </div>
          {voice.listening && <p className="text-xs text-muted-foreground" role="status">Listening… tap ■ when you're done, then check the text.</p>}
          {voice.error && <p className="text-xs text-destructive" role="alert">{voice.error}</p>}
          <Button type="submit" className="h-12 w-full rounded-2xl text-base" disabled={dna.isPending || !text.trim()}>
            <Sparkles aria-hidden /> {dna.isPending ? "Reading…" : "Update DNA"}
          </Button>
        </form>

        <BubbleInfoSheet bubble={infoId ? t.bubbles[infoId] ?? null : null} themes={state.themes} names={Object.fromEntries(Object.values(t.bubbles).map((b) => [b.id, b.name]))}
          sent={!!infoId && ((state.board_meta?.sent_bubble_ids as string[] | undefined) ?? []).includes(infoId)} onOpenChange={(o) => !o && setInfoId(null)} />

        <TripList state={state} onSwitch={(id) => trip.mutate({ trip_id: id }, { onError: fail })}
          onCreate={(name, city, copyFrom) => trip.mutate({ name, city, copy_from_trip_id: copyFrom }, { onError: fail })} />
      </div>
    </>
  );
}
