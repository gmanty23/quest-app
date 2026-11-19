import { RotateCcw, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useReset, useSettings, useUndo } from "@/lib/queries";
import { learnerLabel } from "@/lib/format";
import type { StateView, Telemetry } from "@/lib/types";
import { Card, Chip } from "./parts";

const usd = (x: number) => `$${x.toFixed(x > 0 && x < 0.01 ? 4 : 2)}`;

/** Spend against LLM_BUDGET_USD (all-time, from the usage log; Reset does not clear it). */
export function BudgetBar({ t }: { t: Telemetry }) {
  const share = t.budget_usd > 0 ? Math.min(1, t.spent_usd / t.budget_usd) : 0;
  const over = t.budget_usd > 0 && t.remaining_usd <= 0;
  const color = over ? "bg-destructive" : share > 0.8 ? "bg-amber-500" : "bg-primary";
  return (
    <div data-testid="budget">
      <p className="text-xs">
        Spent {usd(t.spent_usd)} of {usd(t.budget_usd)}
        <span className="text-muted-foreground"> · {usd(t.remaining_usd)} left</span>
      </p>
      <div className="mt-1 h-1.5 rounded-full bg-muted" role="meter" aria-label="AI budget used"
        aria-valuemin={0} aria-valuemax={t.budget_usd} aria-valuenow={t.spent_usd}>
        <div className={`h-1.5 rounded-full ${color}`} style={{ width: `${share * 100}%` }} />
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground">
        {over
          ? "Budget reached: real AI calls are refused. Raise LLM_BUDGET_USD in backend/.env."
          : "Real AI calls stop when the budget is reached (LLM_BUDGET_USD in backend/.env). Reset does not clear the spend."}
      </p>
    </div>
  );
}

export function SystemTab({ t, state, technical }: { t: Telemetry; state: StateView; technical: boolean }) {
  const settings = useSettings();
  const undo = useUndo();
  const reset = useReset();
  const spend = t.llm_spend as { total_cost_usd: number; n_calls: number; by_call: Record<string, { calls: number; cost_usd: number }> };
  const max = Math.max(1, ...Object.values(spend.by_call).map((v) => v.calls));
  return (
    <div className="space-y-3">
      <Card title="Controls">
        <div className="grid grid-cols-2 gap-3 text-xs">
          <label className="block font-medium">Learner
            <select aria-label="Learner" value={t.learner} onChange={(e) => settings.mutate({ learner: e.target.value })} className="mt-1 h-10 w-full rounded-xl border border-border bg-background px-2">
              {t.learners.map((l) => <option key={l} value={l}>{learnerLabel(l)}</option>)}
            </select>
          </label>
          <label className="block font-medium">Adaptability
            <select aria-label="Adaptability" value={t.adaptability} onChange={(e) => settings.mutate({ adaptability: e.target.value as "rigid" | "balanced" | "flexible" })} className="mt-1 h-10 w-full rounded-xl border border-border bg-background px-2">
              {["rigid", "balanced", "flexible"].map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
        </div>
        <p className="mt-2 text-[11px] text-muted-foreground">Adaptability says how fast a learner may change its mind (rigid = slowly, flexible = quickly). The placeholder learner ignores it.</p>
        {settings.isError && <p role="alert" className="mt-2 text-xs text-destructive">{settings.error.message}</p>}
        <div className="mt-3 flex gap-2">
          <Button variant="outline" size="sm" disabled={!state.can_undo || undo.isPending} onClick={() => undo.mutate()}><Undo2 aria-hidden /> Undo last answer</Button>
          <Button variant="outline" size="sm" disabled={reset.isPending}
            onClick={() => { if (window.confirm("Archive the event log and reset to the seed state?")) reset.mutate(); }}><RotateCcw aria-hidden /> Reset to seed</Button>
        </div>
      </Card>
      <Card title="The AI behind the app">
        <div className="flex flex-wrap gap-1.5">
          <Chip tone={t.llm_mock ? "warn" : "good"}>{t.llm_mock ? "Simulated AI (mock mode): no API calls" : `Real AI: ${t.model}`}</Chip>
          <Chip tone={t.geo_mock ? "warn" : "good"}>{t.geo_mock ? "Simulated map data (landmark list)" : "Real OpenStreetMap search"}</Chip>
          <Chip tone={t.pregen_ready ? "good" : "muted"}>{t.pregen_ready ? "Next board is ready" : "No board waiting"}</Chip>
        </div>
        <h4 className="mb-1 mt-3 text-xs font-semibold">AI budget</h4>
        <BudgetBar t={t} />
        <h4 className="mb-1 mt-3 text-xs font-semibold">AI calls and cost</h4>
        <p className="text-xs text-muted-foreground">{spend.n_calls} call{spend.n_calls === 1 ? "" : "s"} · ${spend.total_cost_usd}{t.llm_mock ? " (the mock is free)" : ""}</p>
        <ul className="mt-2 space-y-1.5" aria-label="Calls by kind">
          {Object.entries(spend.by_call).map(([k, v]) => (
            <li key={k} className="text-xs">
              <div className="flex justify-between"><span>{k}</span><span className="text-muted-foreground">{v.calls} · ${v.cost_usd}</span></div>
              <div className="h-1.5 rounded-full bg-muted"><div className="h-1.5 rounded-full bg-primary" style={{ width: `${(v.calls / max) * 100}%` }} /></div>
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Prompts">
        <p className="mb-2 text-[11px] text-muted-foreground">A prompt is the written instruction the AI receives. “Draft” means it was written by the AI assistant and the team has not reviewed it yet.</p>
        <ul className="space-y-1">
          {t.prompts.map((p) => (
            <li key={p.call} className="flex items-center justify-between text-xs">
              <span>{p.call}{technical && <span className="font-mono text-[10px] text-muted-foreground"> {p.version}</span>}</span>
              <Chip tone={p.status === "draft" ? "warn" : "good"}>{p.status === "draft" ? "draft" : "reviewed"}</Chip>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
