import { BookOpenText, ChevronDown } from "lucide-react";
import { createElement, useState } from "react";
import { stepIcon } from "@/lib/steps";
import type { Candidate } from "@/lib/types";

type Photo = NonNullable<Candidate["photo"]>;

/** The icon of a mission step, chosen by code from its wording (lib/steps.ts, DECISIONS #101). */
export function StepIcon({ text }: { text: string }) {
  return (
    <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary" aria-hidden data-testid="step-icon">
      {createElement(stepIcon(text), { className: "size-4" })}
    </span>
  );
}

/** The mission's steps, one icon each, so the plan reads at a glance. */
export function StepList({ steps }: { steps: string[] }) {
  return (
    <ol aria-label="Steps" className="space-y-2" data-testid="steps">
      {steps.map((s) => (
        <li key={s} className="flex items-center gap-3">
          <StepIcon text={s} />
          <span>{s}</span>
        </li>
      ))}
    </ol>
  );
}

/** A real photo of the place from Wikimedia Commons, with its credit (author, licence, file page). Hidden if it fails. */
export function PlacePhoto({ photo, place }: { photo: Photo; place: string }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  return (
    <figure data-testid="place-photo">
      <img src={photo.url} alt={`Photo of ${place}`} loading="lazy" onError={() => setFailed(true)}
        className="aspect-video w-full rounded-xl bg-muted object-cover" />
      <figcaption className="mt-1 text-[10px] leading-snug text-muted-foreground" data-testid="photo-credit">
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
