import { Check, X } from "lucide-react";
import { sourceLabel } from "@/lib/explain";
import { learnerLabel } from "@/lib/format";
import type { Telemetry } from "@/lib/types";
import { Pipeline } from "./OverviewTab";

type Row = Record<string, unknown>;

const ROLE_WORDS: Record<string, string> = { exploit: "safe bet", probe: "test", wildcard: "something new" };

function Entry({ r, technical }: { r: Row; technical: boolean }) {
  const kept = r.status === "kept";
  const km = r.distance_km != null ? `${r.distance_km} km` : null;
  return (
    <li className="rounded-2xl border border-border/60 bg-card p-3" data-status={String(r.status)}>
      <p className="flex items-start gap-2 text-sm font-medium">
        {kept ? <Check className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-label="passed" /> : <X className="mt-0.5 size-4 shrink-0 text-rose-600" aria-label="dropped" />}
        <span>{String(r.title)}</span>
        {r.role ? <span className={`ml-auto shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${r.role === "wildcard" ? "bg-amber-100 text-amber-900" : "bg-muted text-muted-foreground"}`} data-testid="audit-role">
          {ROLE_WORDS[String(r.role)] ?? String(r.role)}{r.attempt === 2 ? " · retry" : ""}
        </span> : null}
      </p>
      <p className="mt-1 pl-6 text-xs text-muted-foreground">
        {kept ? (
          r.source === "approximate" ? (
            <>The AI proposed “{String(r.place_query)}”; not on the map, so placed at <strong>its neighbourhood</strong> (approximate){km && <> · ≈ {km} from you</>}</>
          ) : <>The AI proposed “{String(r.place_query)}”; found on the map as <strong>{String(r.osm_name ?? "–")}</strong>{km && <> · {km} from you</>}
            {r.source ? <> · via {sourceLabel(r.source)}</> : null}</>
        ) : (
          <><strong className="text-foreground">{String(r.reason_plain)}</strong> · the AI proposed “{String(r.place_query)}”</>
        )}
      </p>
      {technical && <p className="mt-1 pl-6 font-mono text-[10px] text-muted-foreground">{String(r.quest_id)} · stage {String(r.stage)}{r.reason ? ` · ${String(r.reason)}` : ""}{r.lat != null ? ` · ${r.lat}, ${r.lng}` : ""}</p>}
    </li>
  );
}

interface BanditCard {
  quest_id: string; title: string; role?: string; p: number; u: number; ucb: number;
  probe_score?: number | null; chosen?: boolean; // active-learning strategies (T4, DECISIONS #106); null = random order
}
interface Notes {
  traveller_model?: string; evidence?: string[]; eta?: number; nu?: number; cards?: BanditCard[];
  strategy?: string; strategy_text?: string; probe_pool?: BanditCard[];
}

const pct = (x: number) => `${Math.round(x * 100)}%`;
/** The probe score a strategy used (older boards only have the UCB score); null means the strategy picked at random. */
const probeScore = (c: BanditCard) => (c.probe_score === undefined ? c.ucb.toFixed(3) : c.probe_score === null ? "random" : c.probe_score.toFixed(3));

/** What the bandit computed for each card: fit p, uncertainty u and the probe score (DECISIONS #104); for the
 *  active-learning strategies (T4) also which rule chose the quests to test and every quest it could choose from. */
function BanditNumbers({ notes, technical }: { notes: Notes; technical: boolean }) {
  if (!notes.cards?.length || notes.nu == null) return null;
  const pool = notes.probe_pool ?? [];
  return (
    <section aria-label="How the bandit chose" data-testid="bandit-numbers">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">How the bandit chose</h3>
      <p className="mb-2 text-xs text-muted-foreground">
        Safe picks have the highest fit. {notes.strategy_text ?? "Quests to test have the best fit + an exploration bonus for interests with little evidence."}
        {" "}(Exploration weight {notes.nu}, learning speed {notes.eta}; both set by "How quickly should the app adapt to you?".)
      </p>
      <table className="w-full text-xs">
        <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-medium">Quest</th><th className="font-medium">Role</th><th className="text-right font-medium">Fit</th><th className="text-right font-medium">Unsure</th><th className="text-right font-medium">Probe score</th></tr></thead>
        <tbody>
          {notes.cards.map((c) => (
            <tr key={c.quest_id} className="border-t border-border/60">
              <td className="py-1 pr-2">{c.title}{technical && <span className="block font-mono text-[10px] text-muted-foreground">{c.quest_id}</span>}</td>
              <td>{c.role === "probe" ? "test" : "safe"}</td>
              <td className="text-right">{pct(c.p)}</td>
              <td className="text-right">{technical ? c.u.toFixed(3) : pct(c.u)}</td>
              <td className="text-right">{c.role === "probe" ? probeScore(c) : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {pool.length > 0 && (
        <details className="mt-2 text-xs" data-testid="probe-pool">
          <summary className="cursor-pointer text-muted-foreground">
            All {pool.length} quests it could test ({pool.filter((c) => c.chosen).length} chosen{notes.strategy && technical ? `, strategy “${notes.strategy}”` : ""})
          </summary>
          <table className="mt-1 w-full">
            <tbody>
              {pool.map((c) => (
                <tr key={c.quest_id} className="border-t border-border/60">
                  <td className="py-1 pr-2">{c.chosen ? "✓ " : ""}{c.title}{technical && <span className="block font-mono text-[10px] text-muted-foreground">{c.quest_id}</span>}</td>
                  <td className="text-right">{pct(c.p)}</td>
                  <td className="text-right">{technical ? c.u.toFixed(3) : pct(c.u)}</td>
                  <td className="text-right">{probeScore(c)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}

/** What a reasoning learner (chain of thoughts) wrote before it scored this board. Nothing for other learners. */
function Reasoning({ notes }: { notes: Notes }) {
  if (!notes.traveller_model && !(notes.evidence ?? []).length) return null;
  return (
    <section aria-label="How the learner reasoned" data-testid="reasoning">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">How the learner reasoned</h3>
      {notes.traveller_model && <p className="mb-2 text-sm">“{notes.traveller_model}”</p>}
      {(notes.evidence ?? []).length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
          {(notes.evidence ?? []).map((e, i) => <li key={i}>{e}</li>)}
        </ul>
      )}
    </section>
  );
}

export function BoardTab({ t, technical }: { t: Telemetry; technical: boolean }) {
  if (t.audit.length === 0) return <p className="text-sm text-muted-foreground">No board yet. Open the Quests tab and the first one is written.</p>;
  const kept = t.audit.filter((a) => a.status === "kept");
  const approx = kept.filter((a) => a.source === "approximate").length; // placed at its neighbourhood (DECISIONS #132)
  const dropped = t.audit.filter((a) => a.status !== "kept");
  const lb = t.last_board as Record<string, unknown>;
  return (
    <div className="space-y-4">
      <div>
        <p className="mb-2 text-sm">Board #{String(lb.board_id)} · written by the “{learnerLabel(String(lb.learner))}” learner's pipeline</p>
        <Pipeline t={t} />
        {technical && <p className="mt-2 font-mono text-[10px] text-muted-foreground">{String(lb.prompt_version)} · {String(lb.latency_s)}s · ${Number(lb.cost_usd ?? 0).toFixed(4)} · scores: {JSON.stringify(lb.scores ?? {})}</p>}
      </div>
      <Reasoning notes={(lb.learner_notes as Notes | undefined) ?? {}} />
      <BanditNumbers notes={(lb.learner_notes as Notes | undefined) ?? {}} technical={technical} />
      <section aria-label="Research">
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
          Sources the AI was given ({((lb.research as Row[] | undefined) ?? []).length})
        </h3>
        {((lb.research as Row[] | undefined) ?? []).length === 0 ? (
          <p className="text-xs text-muted-foreground">None: research is off (mock mode or RESEARCH=off) or nothing was found in time. The AI wrote from its own knowledge.</p>
        ) : (
          <ul className="space-y-1 text-xs" data-testid="research">
            {((lb.research as Row[]) ?? []).map((s) => (
              <li key={String(s.id)}>
                <span className="text-muted-foreground">[{String(s.id)}] </span>
                <a href={String(s.url)} target="_blank" rel="noreferrer" className="text-primary hover:underline">{String(s.title)}</a>
                {technical && <span className="font-mono text-[10px] text-muted-foreground"> · for {String(s.about)}</span>}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-label="Passed the checks">
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
          Passed every check ({kept.length}{approx > 0 ? `, ${approx} at an approximate location` : ""})
        </h3>
        <ul className="space-y-2">{kept.map((r, i) => <Entry key={i} r={r} technical={technical} />)}</ul>
      </section>
      {dropped.length > 0 && (
        <section aria-label="Removed by the checks">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Removed by the checks ({dropped.length})</h3>
          <ul className="space-y-2">{dropped.map((r, i) => <Entry key={i} r={r} technical={technical} />)}</ul>
        </section>
      )}
    </div>
  );
}
