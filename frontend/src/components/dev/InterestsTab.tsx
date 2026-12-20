import { useState } from "react";
import { GLOSSARY, ORIGIN_WORDS, STATUS_WORDS } from "@/lib/explain";
import type { StateView, Telemetry } from "@/lib/types";
import { Chip, ConfidenceMeter, LikingBar } from "./parts";

export function InterestsTab({ t, state, technical }: { t: Telemetry; state: StateView; technical: boolean }) {
  const [help, setHelp] = useState(false);
  const names = Object.fromEntries(t.bubbles.map((b) => [b.id, b.name]));
  const themes = Object.fromEntries(state.themes.map((x) => [x.id, x]));
  const nothingLearns = t.bubbles.length > 0 && t.bubbles.every((b) => b.v <= 1.0001);
  return (
    <div>
      <p className="text-sm">What the app believes about the interests of <strong>{t.trip_name}</strong>.</p>
      <button type="button" aria-expanded={help} onClick={() => setHelp(!help)} className="mt-1 text-xs font-medium text-primary underline-offset-2 hover:underline">
        {help ? "Hide" : "What do these words mean?"}
      </button>
      {help && (
        <dl className="mt-2 space-y-2 rounded-2xl bg-muted/50 p-3 text-xs" aria-label="Glossary">
          {GLOSSARY.map((g) => <div key={g.term}><dt className="font-semibold">{g.term}</dt><dd className="text-muted-foreground">{g.plain}</dd></div>)}
        </dl>
      )}
      <ul className="mt-3 space-y-2">
        {t.bubbles.map((b) => (
          <li key={b.id} className="rounded-2xl border border-border/60 bg-card p-3" data-testid={`bubble-${b.id}`}>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="size-2.5 rounded-full" style={{ background: themes[b.theme]?.color ?? "#78716c" }} aria-hidden />
              <span className="text-sm font-semibold">{b.name}</span>
              <Chip tone={b.status === "active" ? "good" : b.status === "suggested" ? "primary" : "muted"}>{STATUS_WORDS[b.status] ?? b.status}</Chip>
              {b.sent && <Chip tone="primary">Sent to the AI</Chip>}
              {b.d > 0 && <Chip tone="warn">Declined {b.d}× in a row</Chip>}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-3"><LikingBar theta={b.theta} technical={technical} /><ConfidenceMeter v={b.v} technical={technical} /></div>
            <p className="mt-2 text-[11px] text-muted-foreground">
              Origin: {ORIGIN_WORDS[b.origin] ?? b.origin}
              {b.related_to.length > 0 && <> · related to {b.related_to.map((r) => names[r] ?? r).join(", ")}</>}
              {b.aliases.length > 0 && <> · also called {b.aliases.join(", ")}</>}
            </p>
            {technical && (
              <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                {b.id} · θ {b.theta.toFixed(2)} · σ(θ) {b.sigma_theta.toFixed(3)} · v {b.v.toFixed(2)} · 1/√v {b.inv_sqrt_v.toFixed(2)} · d {b.d} · theme {b.theme}
                {b.related_to.length > 0 && ` · related_to ${b.related_to.join(", ")}`}
              </p>
            )}
          </li>
        ))}
        {t.bubbles.length === 0 && <li className="text-sm text-muted-foreground">This trip has no interests yet.</li>}
      </ul>
      {nothingLearns && (
        <p className="mt-3 rounded-xl bg-muted/60 px-3 py-2 text-xs" data-testid="nothing-learns">
          The confidence meters are empty because learning is switched off: the “no learning” control never updates an interest.
        </p>
      )}
    </div>
  );
}
