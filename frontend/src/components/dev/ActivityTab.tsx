import { BookOpen, Circle, Flag, Hand, LayoutGrid, Map as MapIcon, Settings, SlidersHorizontal, Sparkles, Undo2, type LucideIcon } from "lucide-react";
import type { EventRow } from "@/lib/types";

const ICONS: Record<string, LucideIcon> = {
  feedback: Hand, constraint: SlidersHorizontal, interest: Sparkles, board: LayoutGrid, mission: Flag, setting: Settings,
  trip: MapIcon, note: BookOpen, undo: Undo2, other: Circle,
};

function Item({ e, kids, technical }: { e: EventRow; kids: EventRow[]; technical: boolean }) {
  const Icon = ICONS[e.kind] ?? Circle;
  return (
    <li data-kind={e.kind}>
      <div className={`flex items-start gap-2 rounded-xl bg-muted/50 px-2.5 py-1.5 ${e.undone ? "opacity-60" : ""}`}>
        <Icon className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
        <div className="min-w-0 text-xs">
          <p className={e.undone ? "line-through" : ""}>{e.label || e.summary}{e.undone && <span className="ml-1.5 rounded-full bg-muted px-1.5 text-[10px] font-medium no-underline">undone</span>}</p>
          {technical && (
            <p className="font-mono text-[10px] text-muted-foreground">
              {e.type} {e.id}{e.caused_by ? ` ← ${e.caused_by}` : ""} · {e.summary}
              {e.deltas.length > 0 && ` · ${e.deltas.map((d) => `${String(d.bubble_id)} Δθ ${Number(d.dtheta).toFixed(3)} Δv ${Number(d.dv).toFixed(2)}`).join("; ")}`}
            </p>
          )}
        </div>
      </div>
      {kids.length > 0 && (
        <ul className="ml-4 mt-1 space-y-1 border-l border-border pl-2" aria-label="Effects">
          {kids.map((k) => <Item key={k.id} e={k} kids={[]} technical={technical} />)}
        </ul>
      )}
    </li>
  );
}

/** Newest first. An event caused by another one (a constraint added by a decline, a learner update) is nested under its cause. */
export function ActivityTab({ events, technical }: { events: EventRow[]; technical: boolean }) {
  const ids = new Set(events.map((e) => e.id));
  const children = new Map<string, EventRow[]>();
  for (const e of events) {
    if (e.caused_by && ids.has(e.caused_by)) children.set(e.caused_by, [...(children.get(e.caused_by) ?? []), e].sort((a, b) => a.id.localeCompare(b.id)));
  }
  const roots = events.filter((e) => !(e.caused_by && ids.has(e.caused_by)));
  return (
    <div>
      <p className="mb-2 text-sm">Everything that changed, newest first. Effects are shown under what caused them.</p>
      <ul className="space-y-1.5">
        {roots.map((e) => <Item key={e.id} e={e} kids={children.get(e.id) ?? []} technical={technical} />)}
        {roots.length === 0 && <li className="text-sm text-muted-foreground">Nothing has happened yet.</li>}
      </ul>
    </div>
  );
}
