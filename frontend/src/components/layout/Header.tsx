import type { ReactNode } from "react";

export function Header({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  return (
    <header className="flex items-start justify-between gap-3 px-6 pt-8 pb-4">
      <div>
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">{eyebrow}</p>
        <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight">{title}</h1>
      </div>
      {action}
    </header>
  );
}
