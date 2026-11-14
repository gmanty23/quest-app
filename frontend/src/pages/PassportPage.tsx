import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Header } from "@/components/layout/Header";
import { JournalDialog } from "@/components/passport/JournalDialog";
import { Stamp } from "@/components/passport/Stamp";
import { cityLabel } from "@/lib/format";
import { useAppState, usePin } from "@/lib/queries";
import { ErrorBox } from "./QuestsPage";

export function PassportPage() {
  const { data: state, error } = useAppState();
  const pin = usePin();
  const [openId, setOpenId] = useState<string | null>(null);
  if (error && !state) return <ErrorBox message={error.message} />;
  if (!state) return <p className="px-6 pt-10 text-sm text-muted-foreground">Loading your journal…</p>;
  const city = state.trip.city;
  const stamps = state.profile.stamps.filter((s) => s.city === city);
  const open = stamps.find((s) => s.quest_id === openId) ?? null;
  return (
    <>
      <Header eyebrow="Passport · Collected moments" title={`Active Journal: ${cityLabel(city)}`} />
      <p className="mx-6 mb-4 flex items-center gap-2 border-b border-border pb-4 text-sm text-muted-foreground">
        <Sparkles className="size-4 text-primary" aria-hidden /> {stamps.length} stamp{stamps.length === 1 ? "" : "s"}
      </p>
      {stamps.length === 0 ? (
        <p className="mx-6 rounded-3xl border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
          No stamps yet. Complete a mission to collect your first one.
        </p>
      ) : (
        <ul className="grid grid-cols-2 gap-x-4 gap-y-8 px-6 pb-8">
          {stamps.map((s) => (
            <li key={s.quest_id} className="flex flex-col items-center gap-2 text-center">
              <button type="button" onClick={() => setOpenId(s.quest_id)} aria-label={`Open ${s.title}`}>
                <Stamp stamp={s} styles={state.bubble_styles} />
              </button>
              <span className="text-sm font-semibold">{s.title}</span>
            </li>
          ))}
        </ul>
      )}
      <JournalDialog stamp={open} styles={state.bubble_styles} busy={pin.isPending} onOpenChange={(o) => !o && setOpenId(null)}
        onPin={(id, pinned) => pin.mutate({ id, pinned })} />
    </>
  );
}
