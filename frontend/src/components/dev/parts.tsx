import { likingPercent, likingPosition, likingWords, confidenceDots, confidenceWords } from "@/lib/explain";

/** A -2…+2 bar with a marker at θ and the words for it. The marker only moves when a learner or you change θ. */
export function LikingBar({ theta, technical }: { theta: number; technical?: boolean }) {
  const pos = likingPosition(theta);
  const color = theta >= 0.15 ? "bg-emerald-600" : theta <= -0.15 ? "bg-rose-600" : "bg-muted-foreground";
  return (
    <div className="min-w-0" role="meter" aria-label="Liking" aria-valuemin={-2} aria-valuemax={2} aria-valuenow={Number(theta.toFixed(2))}
      aria-valuetext={`${likingWords(theta)}, ${likingPercent(theta)}% fit estimate`}>
      <div className="relative h-2 rounded-full bg-muted">
        <div className="absolute inset-y-0 left-1/2 w-px bg-border" aria-hidden />
        <div className={`absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card ${color}`} style={{ left: `${pos}%` }} aria-hidden />
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground">
        {likingWords(theta)} · {likingPercent(theta)}%{technical ? ` · θ ${theta.toFixed(2)}` : ""}
      </p>
    </div>
  );
}

/** Five dots filled from v (evidence). Empty = nothing has been learned yet. */
export function ConfidenceMeter({ v, technical }: { v: number; technical?: boolean }) {
  const dots = confidenceDots(v);
  return (
    <div role="meter" aria-label="Confidence" aria-valuemin={0} aria-valuemax={5} aria-valuenow={dots} aria-valuetext={confidenceWords(dots)}>
      <div className="flex gap-1" aria-hidden>
        {[0, 1, 2, 3, 4].map((i) => <span key={i} className={`size-2.5 rounded-full ${i < dots ? "bg-primary" : "bg-muted"}`} />)}
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground">{confidenceWords(dots)}{technical ? ` · v ${v.toFixed(2)}` : ""}</p>
    </div>
  );
}

export function Chip({ children, tone = "muted" }: { children: React.ReactNode; tone?: "muted" | "good" | "warn" | "primary" }) {
  const cls = { muted: "bg-muted text-muted-foreground", good: "bg-emerald-100 text-emerald-800", warn: "bg-amber-100 text-amber-900", primary: "bg-primary/10 text-primary" }[tone];
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${cls}`}>{children}</span>;
}

export function Card({ title, children, className = "" }: { title?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-border/60 bg-card p-4 ${className}`} aria-label={title}>
      {title && <h3 className="mb-2 text-sm font-semibold">{title}</h3>}
      {children}
    </section>
  );
}
