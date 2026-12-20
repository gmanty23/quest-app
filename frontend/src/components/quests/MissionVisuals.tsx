import { BookOpenText, ChevronDown, MessagesSquare, Volume2 } from "lucide-react";
import { createElement, useState } from "react";
import { stepIcon } from "@/lib/steps";
import { canSpeak, isEnglish, speak } from "@/lib/speak";
import type { Candidate, StepPhrase } from "@/lib/types";

type Photo = NonNullable<Candidate["photo"]>;

/** The icon of a mission step, chosen by code from its wording (lib/steps.ts). */
export function StepIcon({ text }: { text: string }) {
  return (
    <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary" aria-hidden data-testid="step-icon">
      {createElement(stepIcon(text), { className: "size-4" })}
    </span>
  );
}

/** The mission's steps, one icon each, so the plan reads at a glance; a step where you speak carries its phrase cards. */
export function StepList({ steps, phrases = [] }: { steps: string[]; phrases?: StepPhrase[] }) {
  return (
    <ol aria-label="Steps" className="space-y-2" data-testid="steps">
      {steps.map((s, i) => (
        <li key={s}>
          <div className="flex items-center gap-3">
            <StepIcon text={s} />
            <span>{s}</span>
          </div>
          <PhraseCards phrases={phrases.filter((p) => p.step === i)} />
        </li>
      ))}
    </ol>
  );
}

/** "Say it like a local": what to ask, in the city's language, with a read-aloud and the likely reply. */
export function PhraseCards({ phrases }: { phrases: StepPhrase[] }) {
  if (phrases.length === 0) return null;
  return (
    <div className="mt-2 space-y-2 pl-11">
      {phrases.map((p) => (
        <div key={p.local} className="rounded-2xl border-2 border-secondary/70 bg-secondary/10 px-3.5 py-2.5" data-testid="phrase-card">
          <p className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-[0.14em] text-secondary">
            <MessagesSquare className="size-3.5" aria-hidden /> Say it like a local
          </p>
          <div className="mt-1 flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <p className="font-display text-xl font-bold leading-snug" lang={p.lang ?? undefined} dir="auto">{p.local}</p>
              {!isEnglish(p.lang) && <p className="text-sm italic text-muted-foreground">{p.romanised}</p>}
              {!isEnglish(p.lang) && <p className="text-sm">“{p.en}”</p>}
            </div>
            {canSpeak() && (
              <button type="button" onClick={() => speak(p.local, p.lang)} aria-label={`Hear “${p.en}” spoken`}
                className="shrink-0 rounded-full border-2 border-foreground bg-card p-2 shadow-sticker-sm hover:bg-accent">
                <Volume2 className="size-4" aria-hidden />
              </button>
            )}
          </div>
          {p.hear_local && (
            <p className="mt-1.5 border-t border-secondary/30 pt-1.5 text-xs text-muted-foreground" data-testid="phrase-reply">
              <span className="font-semibold text-foreground">You might hear: </span>
              <span lang={p.lang ?? undefined} dir="auto">{p.hear_local}</span>{!isEnglish(p.lang) && <> · <span className="italic">{p.hear_romanised}</span> · “{p.hear_en}”</>}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

/** A real photo of the place from Wikimedia Commons, with its credit (author, licence, file page). Hidden if it fails. */
export function PlacePhoto({ photo, place, variant = "inline" }: { photo: Photo; place: string; variant?: "inline" | "header" }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  const header = variant === "header";
  return (
    <figure data-testid="place-photo" className={header ? "relative" : undefined}>
      <img src={photo.url} alt={`Photo of ${place}`} loading="lazy" onError={() => setFailed(true)}
        className={header ? "aspect-[16/9] w-full bg-muted object-cover" : "aspect-video w-full rounded-xl bg-muted object-cover"} />
      <figcaption className={header
        ? "absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/60 to-transparent px-3 pb-1.5 pt-4 text-[10px] leading-snug text-white/90 [&_a]:text-white"
        : "mt-1 text-[10px] leading-snug text-muted-foreground"} data-testid="photo-credit">
        Photo: {photo.artist || "unknown author"} ·{" "}
        {photo.license_url ? <a href={photo.license_url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">{photo.license}</a> : photo.license}
        {" · "}
        <a href={photo.page_url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">Wikimedia Commons</a>
      </figcaption>
    </figure>
  );
}

/** The lore paragraph, folded by default: the photo and the steps say what to do; the story is there for who wants it. */
export function Story({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-xs font-semibold text-primary">
        <BookOpenText className="size-3.5" aria-hidden />{open ? "Hide the story" : "Read the story"}
        <ChevronDown className={`size-3.5 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && <p className="mt-1.5" data-testid="lore">{text}</p>}
    </div>
  );
}
