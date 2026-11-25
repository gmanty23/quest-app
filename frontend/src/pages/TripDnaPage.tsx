import { Pencil } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/layout/Header";
import { ArchetypeCard } from "@/components/dna/ArchetypeCard";
import { BatterySlider } from "@/components/dna/BatterySlider";
import { MobilitySlider } from "@/components/dna/MobilitySlider";
import { AdaptabilitySlider } from "@/components/dna/AdaptabilitySlider";
import { BubblePills } from "@/components/dna/BubblePills";
import { BubbleInfoSheet } from "@/components/dna/BubbleInfoSheet";
import { InterestInput } from "@/components/dna/InterestInput";
import { TripList } from "@/components/dna/TripList";
import { Stamp } from "@/components/passport/Stamp";
import { useToast } from "@/components/Toast";
import { cityLabel, initials, safeStorage, summarize } from "@/lib/format";
import { stateKey, useAppState, useArchetype, useBubbleAction, useSettings, useTrip, useUndo } from "@/lib/queries";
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

/** `onTripCreated`: the app opens the Quests tab, where the new city's first board is written. */
export function TripDnaPage({ onTripCreated }: { onTripCreated?: () => void } = {}) {
  const { data: state, error } = useAppState();
  const qc = useQueryClient();
  const toast = useToast();
  const settings = useSettings();
  const bubble = useBubbleAction();
  const trip = useTrip();
  const archetype = useArchetype();
  const undo = useUndo();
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
  const pinned = profile.stamps.filter((s) => s.pinned); // every trip and city: the person's favourites (#133)
  const fail = (e: Error) => setMsg(e.message);
  const bubbles = Object.values(t.bubbles);
  const isNew = (b: Bubble) => !!b.created_at && !!lastSeen.current && b.created_at > lastSeen.current;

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
            <p className="text-sm text-muted-foreground">Pin your favourite missions from their Passport stamp to show them here.</p>
          ) : (
            <ul className="scrollbar-hide flex gap-4 overflow-x-auto pb-2">
              {pinned.map((s) => (
                <li key={s.quest_id} className="flex w-24 shrink-0 flex-col items-center gap-1 text-center text-xs font-medium">
                  <Stamp stamp={s} styles={state.bubble_styles} size="small" tripStyle={state.stamp_styles?.[s.quest_id]} />
                  <span>{s.title}</span>
                  <span className="text-[10px] text-muted-foreground">{cityLabel(s.city)}</span>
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

        <section aria-label="How quickly should the app adapt to you?">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">How quickly should the app adapt to you?</p>
          <AdaptabilitySlider value={t.adaptability} onChange={(v) => settings.mutate({ adaptability: v }, { onError: fail })} />
        </section>

        <section aria-label="Interests">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Active loadout: {cityLabel(t.city)}</p>
          <BubblePills bubbles={bubbles} themes={state.themes} styles={state.bubble_styles} isNew={isNew} onInfo={setInfoId}
            onAction={(id, action) => bubble.mutate({ id, action }, {
              onError: fail,
              onSuccess: () => {
                if (action === "drop") toast.show({ text: `Dropped ${t.bubbles[id]?.name ?? "interest"} from your interests`, actionLabel: "Undo", onAction: () => undo.mutate() });
              },
            })} />
        </section>

        <InterestInput onResult={(r) => toast.show({ text: summarize(r) })} onError={fail} />

        <BubbleInfoSheet bubble={infoId ? t.bubbles[infoId] ?? null : null} themes={state.themes} names={Object.fromEntries(Object.values(t.bubbles).map((b) => [b.id, b.name]))}
          sent={!!infoId && ((state.board_meta?.sent_bubble_ids as string[] | undefined) ?? []).includes(infoId)} onOpenChange={(o) => !o && setInfoId(null)} />

        <TripList state={state} onSwitch={(id) => trip.mutate({ trip_id: id }, { onError: fail })}
          onCreate={(name, city) => trip.mutate({ name, city }, { onError: fail, onSuccess: () => onTripCreated?.() })} />
      </div>
    </>
  );
}
