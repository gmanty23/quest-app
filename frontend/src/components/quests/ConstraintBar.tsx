import { MapPin, X } from "lucide-react";
import { mobilityLevel } from "@/lib/explain";
import type { Trip } from "@/lib/types";

/** Active session constraints (removable) and the "I'm near…" anchor. */
export function ConstraintBar({ trip, onRemove, onAnchor }: { trip: Trip; onRemove: (text: string) => void; onAnchor: () => void }) {
  return (
    <div className="flex flex-wrap gap-2 px-6 pb-3" aria-label="Active constraints">
      <button type="button" onClick={onAnchor} className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium">
        <MapPin className="size-3.5 text-primary" aria-hidden />
        {trip.anchor ? `Near: ${trip.anchor.label}` : "I'm near…"}
      </button>
      {trip.mobility !== "city" && (
        <span className="inline-flex items-center rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium" data-testid="mobility-chip">
          {mobilityLevel(trip.mobility).label}
        </span>
      )}
      {trip.session_constraints.map((c) => (
        <span key={c.text} className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-primary/10 px-3 py-1.5 text-xs font-medium text-primary">
          {c.text}
          <button type="button" aria-label={`Remove constraint ${c.text}`} onClick={() => onRemove(c.text)}>
            <X className="size-3.5" aria-hidden />
          </button>
        </span>
      ))}
    </div>
  );
}
