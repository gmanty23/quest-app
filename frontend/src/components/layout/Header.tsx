import { Wrench } from "lucide-react";
import type { ReactNode } from "react";
import { useDevMode } from "@/components/dev/DevMode";

export function Header({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  const dev = useDevMode();
  return (
    <header className="flex items-start justify-between gap-3 px-6 pt-8 pb-4">
      <div>
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">{eyebrow}</p>
        <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight">{title}</h1>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {action}
        <button type="button" aria-label="Developer Mode" aria-pressed={dev.open} onClick={() => dev.setOpen(!dev.open)}
          className="rounded-full border border-border bg-card p-3 text-muted-foreground hover:text-foreground">
          <Wrench className="size-5" aria-hidden />
        </button>
      </div>
    </header>
  );
}
