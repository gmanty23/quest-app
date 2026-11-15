import { Check, TriangleAlert } from "lucide-react";
import { Sheet } from "@/components/ui/sheet";
import { whyThisQuest } from "@/lib/explain";
import type { Card, Trip } from "@/lib/types";

interface Props {
  card: Card | null;
  trip: Trip;
  names: Record<string, string>;
  audit: Record<string, unknown> | undefined;
  learner: string;
  onOpenChange: (open: boolean) => void;
}

/** "Why this quest?": the interests it came from, what the checks said, and why there is (or is no) fit estimate. */
export function WhySheet({ card, trip, names, audit, learner, onOpenChange }: Props) {
  const why = card ? whyThisQuest(card, trip, names, audit, learner) : null;
  return (
    <Sheet open={card != null} onOpenChange={onOpenChange} title="Why this quest?" description={card?.candidate.title}>
      {card && why && (
        <div className="space-y-4 text-sm">
          <section aria-label="Why it was chosen">
            <p className="font-medium">{why.role}</p>
            <p className="mt-1 text-muted-foreground">
              Built from: {why.interests.map((n, i) => <span key={n}>{i > 0 && " + "}<strong className="text-foreground">{n}</strong></span>)}
              <span className="ml-1 text-xs">({card.why})</span>
            </p>
          </section>
          <section aria-label="What the checks said">
            <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">What the checks said</h3>
            <ul className="space-y-1.5">
              {why.checks.map((c) => (
                <li key={c.text} className="flex items-start gap-2" data-ok={c.ok}>
                  {c.ok ? <Check className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-label="ok" /> : <TriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-600" aria-label="note" />}
                  <span>{c.text}</span>
                </li>
              ))}
            </ul>
          </section>
          <section aria-label="Fit estimate">
            <h3 className="mb-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">Fit estimate</h3>
            <p data-testid="why-estimate">{why.estimate}</p>
          </section>
        </div>
      )}
    </Sheet>
  );
}
