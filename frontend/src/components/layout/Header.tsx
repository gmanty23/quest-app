import { Wrench } from "lucide-react";
import type { ReactNode } from "react";
import { useDevMode } from "@/components/dev/DevMode";

export function Header({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  const dev = useDevMode();
  return (
    // the title gets the full width under the eyebrow and the buttons, so a header action never squeezes it
    <header className="px-6 pt-8 pb-4">
      <div className="flex items-center justify-between gap-3">
        <p className="min-w-0 -rotate-1 truncate rounded-sm bg-accent px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.16em] text-accent-foreground">{eyebrow}</p>
      <div className="flex shrink-0 items-center gap-2">
        {action}
        <button type="button" aria-label="Developer Mode" aria-pressed={dev.open} onClick={() => dev.setOpen(!dev.open)}
          className="rounded-full border-2 border-foreground bg-card p-3 text-foreground shadow-sticker-sm hover:bg-accent">
          <Wrench className="size-5" aria-hidden />
        </button>
      </div>
      </div>
      <h1 className="mt-3 font-display text-[2rem] font-extrabold leading-[1.05] tracking-tight">{title}</h1>
    </header>
  );
}
