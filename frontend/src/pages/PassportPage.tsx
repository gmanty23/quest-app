import { Flag, Images, Sparkles, Stamp as StampIcon } from "lucide-react";
import { useState } from "react";
import { Header } from "@/components/layout/Header";
import { JournalDialog } from "@/components/passport/JournalDialog";
import { Stamp } from "@/components/passport/Stamp";
import { TripGallery } from "@/components/proofs/TripGallery";
import { TripRecap } from "@/components/proofs/TripRecap";
import { TrophyShelf } from "@/components/trophies/TrophyShelf";
import { Chip } from "@/components/ui/sheet";
import { cityLabel } from "@/lib/format";
import { isBeingDrawn, useAppState, usePin } from "@/lib/queries";
import { ErrorBox } from "./QuestsPage";

export function PassportPage() {
  const { data: state, error } = useAppState();
  const [openId, setOpenId] = useState<string | null>(null);
  const pin = usePin();
  const [tab, setTab] = useState<"stamps" | "gallery">("stamps");
  const [galleryTrip, setGalleryTrip] = useState<string | null>(null);
  const [recap, setRecap] = useState(false);
  if (error && !state) return <ErrorBox message={error.message} />;
  if (!state) return <p className="px-6 pt-10 text-sm text-muted-foreground">Loading your journal…</p>;
  const { trip } = state;
  const city = trip.city;
  const stamps = state.profile.stamps.filter((s) => s.city === city);
  const open = stamps.find((s) => s.quest_id === openId) ?? null;
  // the gallery of the current trip (live) or of a past trip (its summary); only trips with photos are offered
  const pastWithPhotos = state.trips.filter((t) => t.trip_id !== trip.trip_id && (t.proofs ?? []).length > 0);
  const shown = galleryTrip && galleryTrip !== trip.trip_id ? pastWithPhotos.find((t) => t.trip_id === galleryTrip) : undefined;
  const galleryProofs = shown ? shown.proofs ?? [] : trip.proofs ?? [];
  const minutes = stamps.reduce((n, s) => {
    const ms = Date.parse(s.completed_at) - Date.parse(s.started_at);
    return Number.isFinite(ms) && ms > 0 ? n + ms / 60000 : n;
  }, 0);
  const finish = (
    <button type="button" onClick={() => setRecap(true)} aria-label="Finish trip"
      className="flex items-center gap-1.5 rounded-full border-2 border-foreground bg-card shadow-sticker-sm hover:bg-accent px-3.5 py-3 font-display text-sm font-bold text-primary">
      <Flag className="size-4" aria-hidden /> Finish trip
    </button>
  );
  return (
    <>
      <Header eyebrow="Passport · Collected moments" title={`Active Journal: ${cityLabel(city)}`} action={finish} />
      <TrophyShelf trophies={state.trophies ?? []} />

      <div role="tablist" aria-label="Passport view" className="glass shadow-soft mx-6 mb-3 flex rounded-full border border-border/60 p-1">
        {([["stamps", `Stamps · ${stamps.length}`, StampIcon], ["gallery", `Gallery · ${(trip.proofs ?? []).length}`, Images]] as const).map(([id, label, Icon]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
            className={`flex flex-1 items-center justify-center gap-2 rounded-full py-2.5 text-sm font-medium ${tab === id ? "bg-primary/10 text-primary" : "text-muted-foreground"}`}>
            <Icon className="size-4" aria-hidden /> {label}
          </button>
        ))}
      </div>

      {tab === "stamps" ? (
        <>
          <div className="mx-6 mb-4 flex items-center gap-2 border-b border-border pb-4 text-sm text-muted-foreground">
            <p className="flex items-center gap-2"><Sparkles className="size-4 text-primary" aria-hidden /> {stamps.length} stamp{stamps.length === 1 ? "" : "s"}</p>
          </div>
          {stamps.length === 0 ? (
            <p className="mx-6 rounded-3xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              No stamps yet. Complete a mission to collect your first one.
            </p>
          ) : (
            <ul className="grid grid-cols-2 gap-x-4 gap-y-8 px-6 pb-8">
              {stamps.map((s) => (
                <li key={s.quest_id} className="flex flex-col items-center gap-2 text-center">
                  <button type="button" onClick={() => setOpenId(s.quest_id)} aria-label={`Open ${s.title}`}>
                    <Stamp stamp={s} styles={state.bubble_styles} tripStyle={state.stamp_styles?.[s.quest_id]}
                      drawing={isBeingDrawn(s, state.stamp_art_modes ?? [])} />
                  </button>
                  <span className="text-sm font-semibold">{s.pinned && <span className="text-primary" aria-label="pinned to showcase">📌 </span>}{s.title}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <div className="px-6 pb-32">
          {pastWithPhotos.length > 0 && (
            <div className="mb-4 flex flex-wrap gap-2" aria-label="Which trip">
              <Chip active={!shown} onClick={() => setGalleryTrip(null)}>This trip</Chip>
              {pastWithPhotos.map((t) => (
                <Chip key={t.trip_id} active={shown?.trip_id === t.trip_id} onClick={() => setGalleryTrip(t.trip_id)}>
                  {t.name || cityLabel(t.city)}
                </Chip>
              ))}
            </div>
          )}
          <TripGallery tripId={shown?.trip_id ?? trip.trip_id} proofs={galleryProofs} />
        </div>
      )}

      <JournalDialog stamp={open} styles={state.bubble_styles} tripStyle={open ? state.stamp_styles?.[open.quest_id] : undefined}
        artModes={state.stamp_art_modes ?? []} onPin={(id, pinned) => pin.mutate({ id, pinned })} pinBusy={pin.isPending}
        onOpenChange={(o) => !o && setOpenId(null)} />
      <TripRecap open={recap} onOpenChange={setRecap} tripId={trip.trip_id} tripName={trip.name} city={city}
        proofs={trip.proofs ?? []} stamps={stamps.length} minutes={minutes} trophies={state.trophies ?? []} since={trip.created_at} />
    </>
  );
}
