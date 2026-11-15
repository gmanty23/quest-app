import { useState } from "react";
import { Sheet } from "@/components/ui/sheet";
import { safeStorage } from "@/lib/format";
import { useAppState, useTelemetry } from "@/lib/queries";
import { ActivityTab } from "./ActivityTab";
import { BoardTab } from "./BoardTab";
import { useDevMode } from "./DevMode";
import { InterestsTab } from "./InterestsTab";
import { OverviewTab } from "./OverviewTab";
import { SystemTab } from "./SystemTab";

const TABS = [["overview", "Overview"], ["interests", "Interests"], ["board", "Last board"], ["activity", "Activity"], ["system", "System"]] as const;
type TabId = (typeof TABS)[number][0];
const KEY = "dev:technical";

function readTechnical(): boolean {
  try {
    return safeStorage()?.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

/** Developer Mode: the AI's workbench. Opens in plain language; the Technical switch adds the numbers and ids. */
export function DevDrawer() {
  const { open, setOpen } = useDevMode();
  const { data: state } = useAppState();
  const { data: t, error } = useTelemetry(open, state?.event_count ?? 0);
  const [tab, setTab] = useState<TabId>("overview");
  const [technical, setTechnical] = useState(readTechnical);

  function choose(v: boolean) {
    setTechnical(v);
    try {
      safeStorage()?.setItem(KEY, v ? "1" : "0");
    } catch {
      /* storage unavailable: the choice just lasts for this visit */
    }
  }
  function onKey(e: React.KeyboardEvent, i: number) {
    const next = e.key === "ArrowRight" ? (i + 1) % TABS.length : e.key === "ArrowLeft" ? (i + TABS.length - 1) % TABS.length : -1;
    if (next < 0) return;
    e.preventDefault();
    setTab(TABS[next][0]);
    document.getElementById(`dev-tab-${TABS[next][0]}`)?.focus();
  }

  return (
    <Sheet open={open} onOpenChange={setOpen} title="Developer Mode"
      description="The AI's workbench: what it believes about you, what it did on the last board, and what it cost. Travellers never see this.">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div role="group" aria-label="Level of detail" className="inline-flex rounded-full border border-border bg-background p-0.5 text-xs">
          {([["Simple", false], ["Technical", true]] as const).map(([label, v]) => (
            <button key={label} type="button" aria-pressed={technical === v} onClick={() => choose(v)}
              className={`rounded-full px-3 py-1 font-medium ${technical === v ? "bg-primary text-primary-foreground" : "text-muted-foreground"}`}>{label}</button>
          ))}
        </div>
        <span className="text-[11px] text-muted-foreground">{technical ? "θ, v, ids and stage codes shown" : "plain words"}</span>
      </div>
      <div role="tablist" aria-label="Developer Mode sections" className="scrollbar-hide mb-3 flex gap-1 overflow-x-auto border-b border-border">
        {TABS.map(([id, label], i) => (
          <button key={id} id={`dev-tab-${id}`} type="button" role="tab" aria-selected={tab === id} aria-controls="dev-panel" tabIndex={tab === id ? 0 : -1}
            onClick={() => setTab(id)} onKeyDown={(e) => onKey(e, i)}
            className={`-mb-px shrink-0 border-b-2 px-3 py-2 text-xs font-medium ${tab === id ? "border-primary text-primary" : "border-transparent text-muted-foreground"}`}>{label}</button>
        ))}
      </div>
      <div id="dev-panel" role="tabpanel" aria-labelledby={`dev-tab-${tab}`}>
        {error && <p role="alert" className="text-sm text-destructive">{error.message}</p>}
        {!t && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
        {t && state && tab === "overview" && <OverviewTab t={t} state={state} technical={technical} />}
        {t && state && tab === "interests" && <InterestsTab t={t} state={state} technical={technical} />}
        {t && tab === "board" && <BoardTab t={t} technical={technical} />}
        {t && tab === "activity" && <ActivityTab events={t.events} technical={technical} />}
        {t && state && tab === "system" && <SystemTab t={t} state={state} technical={technical} />}
      </div>
    </Sheet>
  );
}
