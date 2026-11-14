import { useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Brain, Coffee, Landmark, Map, Palette, ShoppingBag, Sparkles, Star, Sword, Wine, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogDescription, DialogPortal, DialogTitle } from "@/components/ui/dialog";
import { journalMissions, type CompletedMission } from "@/lib/passport-state";

const stampIcons = { wine: Wine, coffee: Coffee, sword: Sword, art: Palette, map: Map, landmark: Landmark, shopping: ShoppingBag };

export function Stamp({ entry, size = "grid" }: { entry: CompletedMission; size?: "grid" | "large" | "small" }) {
  const Icon = stampIcons[entry.stampIcon];
  const sizeClass = size === "large" ? "w-36" : size === "small" ? "w-24" : "w-full max-w-36";
  return (
    <div className={`passport-stamp glass relative flex aspect-square shrink-0 items-center justify-center overflow-hidden rounded-full border-[6px] border-card/90 text-primary shadow-soft ${sizeClass}`}>
      {entry.badgeImage ? <img src={entry.badgeImage} alt={`${entry.title} badge`} className="h-full w-full rounded-full object-cover" /> : <>
      <div className="absolute inset-2 rounded-full border border-dashed border-primary/40" />
      <span className={`absolute text-[8px] font-semibold uppercase ${size === "small" ? "top-4" : "top-6"}`}>Wayfarer</span>
      <Icon className={`mb-1 ${size === "small" ? "size-7" : "size-9"}`} strokeWidth={1.4} aria-hidden="true" />
      <span className={`absolute text-[10px] font-semibold uppercase ${size === "small" ? "bottom-3" : "bottom-5"}`}>{entry.city}</span>
      </>}
    </div>
  );
}

export function PassportView({ completedMissions, onTogglePin }: { completedMissions: CompletedMission[]; onTogglePin: (id: string) => void }) {
  const [selected, setSelected] = useState<CompletedMission | null>(null);
  const journal = journalMissions(completedMissions);
  const liveSelected = selected ? (completedMissions.find((entry) => entry.id === selected.id) ?? null) : null;
  return (
    <div className="animate-in fade-in slide-in-from-bottom-2 duration-300 motion-reduce:animate-none">
      <header className="pb-8 pt-14">
        <p className="text-xs font-semibold uppercase text-primary">Passport · Collected moments</p>
        <h1 className="mt-2 text-4xl font-semibold leading-tight text-foreground">Active Journal: Florence</h1>
        <p className="mt-4 flex items-center gap-2 text-xs text-muted-foreground"><Sparkles size={14} className="text-primary" />{journal.length} stamps</p>
      </header>
      <div className="grid grid-cols-2 gap-x-5 gap-y-8 border-t border-border/70 pt-8">
        {journal.map((entry) => (
          <Button key={entry.id} variant="ghost" aria-label={`Open memory: ${entry.title}, ${entry.city}`} onClick={() => setSelected(entry)} className="h-auto min-w-0 flex-col gap-3 whitespace-normal rounded-3xl p-1 pb-3 hover:bg-primary/5 [&_svg]:size-9">
            <Stamp entry={entry} />
            <span className="w-full text-center text-sm font-semibold leading-snug text-foreground">{entry.title}</span>
          </Button>
        ))}
      </div>
      <Dialog open={liveSelected !== null} onOpenChange={(open) => { if (!open) setSelected(null); }}>
        <DialogPortal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-foreground/20 backdrop-blur-sm" />
          <DialogPrimitive.Content className="glass fixed inset-y-0 left-1/2 z-50 h-dvh w-full max-w-md -translate-x-1/2 overflow-y-auto border-x border-border px-6 pb-10 pt-7 shadow-soft data-[state=open]:animate-in data-[state=open]:slide-in-from-bottom-4 motion-reduce:animate-none">
            {liveSelected && <>
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold uppercase text-primary">Journal Entry</p>
                <DialogClose asChild><Button variant="outline" size="icon" aria-label="Close journal entry" title="Close journal entry" className="glass h-11 w-11 rounded-full border-primary/20 text-primary"><X /></Button></DialogClose>
              </div>
              <div className="my-5 flex justify-center"><Stamp entry={liveSelected} size="large" /></div>
              <DialogTitle className="text-center text-3xl font-semibold leading-tight">{liveSelected.title}</DialogTitle>
              <DialogDescription className="mt-2 text-center">{liveSelected.city} · A collected memory</DialogDescription>
              {liveSelected.rating > 0 && <div role="img" aria-label={`${liveSelected.rating} out of 5 stars`} className="mt-3 flex justify-center gap-1">{[1, 2, 3, 4, 5].map((star) => <Star key={star} size={16} className={star <= liveSelected.rating ? "fill-primary text-primary" : "text-primary/25"} />)}</div>}
              <figure className="mt-6"><img src={liveSelected.image} alt={liveSelected.imageAlt} loading="lazy" width={1024} height={768} className="aspect-[4/3] w-full rounded-3xl bg-muted object-cover" /></figure>
              <section className="mt-7">
                <h2 className="text-[10px] font-semibold uppercase text-muted-foreground">Personal Note</h2>
                <blockquote className="mt-3 whitespace-pre-wrap break-words border-l-2 border-primary/40 pl-4 font-serif text-xl italic leading-relaxed text-foreground">{liveSelected.note ? `“${liveSelected.note}”` : "A moment to remember."}</blockquote>
              </section>
              <Button variant="outline"
                type="button"
                onClick={() => onTogglePin(liveSelected.id)}
                aria-pressed={liveSelected.pinned}
                className={`mt-5 flex w-full items-center justify-center gap-2 rounded-2xl border py-3.5 text-sm font-semibold transition-all active:scale-[0.98] ${liveSelected.pinned ? "border-primary/40 bg-primary/10 text-primary shadow-soft" : "border-border bg-card text-muted-foreground hover:text-foreground"}`}
              >
                <Star size={16} className={liveSelected.pinned ? "fill-primary text-primary" : "text-muted-foreground"} />
                {liveSelected.pinned ? "Pinned to Showcase" : "Pin to Showcase"}
              </Button>
              <section className="mt-7 rounded-3xl border border-primary/15 bg-primary/5 p-5">
                <h2 className="flex items-center gap-2 text-xs font-semibold text-primary"><Brain size={18} />AI Cultural Insight</h2>
                <p className="mt-3 text-sm leading-relaxed text-foreground">{liveSelected.insight}</p>
              </section>
            </>}
          </DialogPrimitive.Content>
        </DialogPortal>
      </Dialog>
    </div>
  );
}
