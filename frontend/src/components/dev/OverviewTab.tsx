import { ArrowRight } from "lucide-react";
import { learnerLabel } from "@/lib/format";
import { useSettings } from "@/lib/queries";
import type { StateView, Telemetry } from "@/lib/types";
import { Card, Chip } from "./parts";

const STEPS = [
  { key: "interests_sent", title: "Interests sent", note: "to the quest-writing AI" },
  { key: "written", title: "Quests written", note: "by the AI" },
  { key: "kept", title: "Passed the checks", note: "real place, your rules" },
  { key: "shown", title: "Shown on the board", note: "the cards you saw" },
] as const;

export function Pipeline({ t }: { t: Telemetry }) {
  const p = t.pipeline;
  if (!p) return <p className="text-sm text-muted-foreground">No board yet. Open the Quests tab and the first one is written.</p>;
  return (
    <div>
      <ol className="flex flex-wrap items-stretch gap-1.5" aria-label="How the last board was made">
        {STEPS.map((s, i) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <div className="rounded-xl border border-border/60 bg-background px-3 py-2 text-center" data-testid={`step-${s.key}`}>
              <p className="text-xl font-semibold leading-none">{p[s.key]}</p>
              <p className="mt-1 text-[11px] font-medium">{s.title}</p>
              <p className="text-[10px] text-muted-foreground">{s.note}</p>
            </div>
            {i < STEPS.length - 1 && <ArrowRight className="size-4 text-muted-foreground" aria-hidden />}
          </li>
        ))}
      </ol>
      {p.dropped.length > 0 ? (
        <ul className="mt-3 space-y-1" aria-label="What the checks removed">
          {p.dropped.map((d) => (
            <li key={d.stage} className="flex items-center gap-2 text-xs"><Chip tone="warn">{d.count}</Chip> {d.label}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-xs text-muted-foreground">Nothing had to be removed: every quest the AI wrote passed the checks.</p>
      )}
      {p.retry && <p className="mt-2 rounded-xl bg-muted/60 px-3 py-2 text-xs" data-testid="pipeline-retry">{p.retry}</p>}
    </div>
  );
}

export function OverviewTab({ t, state, technical }: { t: Telemetry; state: StateView; technical: boolean }) {
  const placeholder = t.learner === "passthrough";
  const spend = t.llm_spend as { total_cost_usd: number; n_calls: number };
  const settings = useSettings();
  return (
    <div className="space-y-3">
      <Card title="Is the AI learning?">
        <label className="mb-3 block text-xs font-medium">Learning method
          <select aria-label="Learner" value={t.learner}
            onChange={(e) => settings.mutate({ learner: e.target.value })}
            className="mt-1 h-10 w-full rounded-xl border border-border bg-background px-2 text-sm">
            {t.learners.map((l) => <option key={l} value={l}>{learnerLabel(l)}</option>)}
          </select>
        </label>
        {settings.isError && <p role="alert" className="mb-2 text-xs text-destructive">{settings.error.message}</p>}
        <p className="text-sm font-medium" data-testid="learning-answer">
          {placeholder ? "No: learning is switched off (control)." : `Yes, through the “${learnerLabel(t.learner)}” learner.`}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">{t.learner_summary}</p>
        {placeholder && (
          <p className="mt-2 rounded-xl bg-muted/60 px-3 py-2 text-xs">
            Your interests only change when you Keep, Restore, type or drop them. Accepting and declining quests is recorded, but nothing is adjusted.
            Pick another learning method above to switch learning on.
          </p>
        )}
        {technical && <p className="mt-2 text-[11px] text-muted-foreground">learner = {t.learner} · adaptability = {t.adaptability} · available: {t.learners.join(", ")}</p>}
      </Card>
      <Card title="How the last board was made"><Pipeline t={t} /></Card>
      <Card title="At a glance">
        <div className="flex flex-wrap gap-1.5">
          <Chip tone="primary">Trip: {t.trip_name}</Chip>
          <Chip>{t.n_events} things recorded</Chip>
          <Chip>{t.feedback_count} answers from you</Chip>
          <Chip>{spend.n_calls} AI call{spend.n_calls === 1 ? "" : "s"} · ${Number(spend.total_cost_usd.toFixed(4))}</Chip>
          <Chip tone={t.budget_usd > 0 && t.remaining_usd <= 0 ? "warn" : "muted"}>
            Budget: ${t.spent_usd.toFixed(2)} of ${t.budget_usd.toFixed(2)} spent
          </Chip>
          <Chip tone={t.llm_mock ? "warn" : "good"}>{t.llm_mock ? "Simulated AI (mock)" : `Real AI: ${t.model}`}</Chip>
          <Chip tone={t.geo_mock ? "warn" : "good"}>{t.geo_mock ? "Simulated map data (mock)" : "Real map search"}</Chip>
          {t.pregen_ready && <Chip tone="good">Next board is ready</Chip>}
          {state.can_undo && <Chip>You can undo your last answer</Chip>}
        </div>
      </Card>
    </div>
  );
}
