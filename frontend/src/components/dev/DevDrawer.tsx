import { RotateCcw, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { useAppState, useReset, useSettings, useTelemetry, useUndo } from "@/lib/queries";
import { useDevMode } from "./DevMode";

const th = "px-2 py-1 text-left font-semibold text-muted-foreground";
const td = "px-2 py-1 align-top";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-5" aria-label={`${title} panel`}>
      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

/** Developer Mode: what the AI knows and did. Learner switch, adaptability, bubble state, verification audit,
 *  event stream (with learner deltas), LLM spend, prompt versions. Read-only apart from the switches. */
export function DevDrawer() {
  const { open, setOpen } = useDevMode();
  const { data: state } = useAppState();
  const { data: t, error } = useTelemetry(open, state?.event_count ?? 0);
  const settings = useSettings();
  const undo = useUndo();
  const reset = useReset();
  const spend = (t?.llm_spend ?? { total_cost_usd: 0, n_calls: 0, by_call: {} }) as {
    total_cost_usd: number; n_calls: number; by_call: Record<string, { calls: number; cost_usd: number }>;
  };

  return (
    <Sheet open={open} onOpenChange={setOpen} title="Developer Mode" description="The AI's internal state. Nothing here is shown to travellers.">
      {error && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
      {!t && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
      {t && state && (
        <div className="text-xs">
          <p className="flex flex-wrap gap-2">
            <span className="rounded-full bg-muted px-2 py-1">LLM: {t.llm_mock ? "MOCK" : t.model}</span>
            <span className="rounded-full bg-muted px-2 py-1">Geocoding: {t.geo_mock ? "MOCK (landmarks)" : "Nominatim"}</span>
            <span className="rounded-full bg-muted px-2 py-1">{t.n_events} events</span>
          </p>

          <Section title="Learner">
            <div className="grid grid-cols-2 gap-3">
              <label className="block font-medium">Learner
                <select aria-label="Learner" value={t.learner} onChange={(e) => settings.mutate({ learner: e.target.value })}
                  className="mt-1 h-10 w-full rounded-xl border border-border bg-background px-2">
                  {t.learners.map((l) => <option key={l} value={l}>{l}</option>)}
                </select>
              </label>
              <label className="block font-medium">Adaptability
                <select aria-label="Adaptability" value={t.adaptability}
                  onChange={(e) => settings.mutate({ adaptability: e.target.value as "rigid" | "balanced" | "flexible" })}
                  className="mt-1 h-10 w-full rounded-xl border border-border bg-background px-2">
                  {["rigid", "balanced", "flexible"].map((a) => <option key={a} value={a}>{a}</option>)}
                </select>
              </label>
            </div>
            {t.learner === "passthrough" && <p className="mt-2 text-muted-foreground">passthrough = placeholder: no estimates, no learning (plug-ins come later).</p>}
            {settings.isError && <p role="alert" className="mt-2 text-destructive">{settings.error.message}</p>}
            <div className="mt-3 flex gap-2">
              <Button variant="outline" size="sm" disabled={!state.can_undo || undo.isPending} onClick={() => undo.mutate()}>
                <Undo2 aria-hidden /> Undo last feedback
              </Button>
              <Button variant="outline" size="sm" disabled={reset.isPending}
                onClick={() => { if (window.confirm("Archive the event log and reset to the seed state?")) reset.mutate(); }}>
                <RotateCcw aria-hidden /> Reset to seed
              </Button>
            </div>
          </Section>

          <Section title="Bubble state">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px]">
                <thead><tr><th className={th}>Bubble</th><th className={th}>Theme</th><th className={th}>Status</th><th className={th}>θ</th><th className={th}>σ(θ)</th><th className={th}>v</th><th className={th}>1/√v</th><th className={th}>d</th><th className={th}>Sent</th><th className={th}>Links</th></tr></thead>
                <tbody>
                  {t.bubbles.map((b) => (
                    <tr key={b.id} className="border-t border-border/60" data-testid={`bubble-${b.id}`}>
                      <td className={td}>{b.name}{b.aliases.length > 0 && <span className="text-muted-foreground"> (aka {b.aliases.join(", ")})</span>}</td>
                      <td className={td}>{b.theme}</td>
                      <td className={td}>{b.status} <span className="text-muted-foreground">{b.origin}</span></td>
                      <td className={td}>{b.theta.toFixed(2)}</td><td className={td}>{b.sigma_theta.toFixed(3)}</td>
                      <td className={td}>{b.v.toFixed(2)}</td><td className={td}>{b.inv_sqrt_v.toFixed(2)}</td>
                      <td className={td}>{b.d}</td><td className={td}>{b.sent ? "✓" : ""}</td>
                      <td className={td}>{b.related_to.length > 0 ? `← ${b.related_to.join(", ")}` : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>

          <Section title="Last board">
            {t.audit.length === 0 ? <p className="text-muted-foreground">No board yet.</p> : (
              <>
                <p className="mb-2 text-muted-foreground">
                  board #{String(t.last_board.board_id)} · learner {String(t.last_board.learner)} · ${Number(t.last_board.cost_usd ?? 0).toFixed(4)} · {String(t.last_board.latency_s)}s · {String(t.last_board.prompt_version)}
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[460px]">
                    <thead><tr><th className={th}>LLM place_query</th><th className={th}>OSM name</th><th className={th}>km</th><th className={th}>Result</th></tr></thead>
                    <tbody>
                      {t.audit.map((a, i) => (
                        <tr key={i} className="border-t border-border/60">
                          <td className={td}>{String(a.place_query)}</td><td className={td}>{String(a.osm_name ?? "–")}</td>
                          <td className={td}>{a.distance_km != null ? String(a.distance_km) : "–"}</td>
                          <td className={td}>{a.status === "kept" ? `kept (${String(a.source)})` : `dropped: ${String(a.reason)}`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </Section>

          <Section title="Event stream">
            <ul className="space-y-1">
              {t.events.map((e) => (
                <li key={e.id} className={`rounded-lg bg-muted/50 px-2 py-1 ${e.undone ? "line-through opacity-60" : ""}`}>
                  <span className="font-semibold">{e.type}</span> <span className="text-muted-foreground">{e.id}{e.caused_by ? ` ← ${e.caused_by}` : ""}</span>
                  <div>{e.summary}</div>
                  {e.deltas.length > 0 && <div className="text-muted-foreground">{e.deltas.map((d) => `${String(d.bubble_id)}: Δθ ${Number(d.dtheta).toFixed(3)}, Δv ${Number(d.dv).toFixed(2)}`).join(" · ")}</div>}
                </li>
              ))}
              {t.events.length === 0 && <li className="text-muted-foreground">No events yet.</li>}
            </ul>
          </Section>

          <Section title="LLM spend">
            <p>${spend.total_cost_usd} · {spend.n_calls} calls</p>
            <ul className="mt-1 text-muted-foreground">
              {Object.entries(spend.by_call).map(([k, v]) => <li key={k}>{k}: {v.calls} calls, ${v.cost_usd}</li>)}
            </ul>
          </Section>

          <Section title="Prompt versions in use">
            <ul>{t.prompts.map((p) => <li key={p.call}>{p.call}.{p.version} <span className="text-muted-foreground">({p.status})</span></li>)}</ul>
          </Section>
        </div>
      )}
    </Sheet>
  );
}
