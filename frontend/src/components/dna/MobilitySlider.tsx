import { MOBILITY_LEVELS, type Mobility } from "@/lib/explain";

/** "How far will you go?" (per trip): plain levels, not kilometres. Enforced in code once "I'm near…" is set. */
export function MobilitySlider({ value, onChange, hasAnchor }: { value: Mobility; onChange: (v: Mobility) => void; hasAnchor: boolean }) {
  const i = MOBILITY_LEVELS.findIndex((l) => l.id === value);
  const cur = MOBILITY_LEVELS[i];
  return (
    <div className="glass rounded-3xl border border-border/60 p-5">
      <input
        type="range" min={0} max={MOBILITY_LEVELS.length - 1} step={1} value={i} aria-label="How far will you go?"
        aria-valuetext={cur.label} className="dna-slider w-full"
        style={{ ["--dna-progress" as string]: `${(i / (MOBILITY_LEVELS.length - 1)) * 100}%` }}
        onChange={(e) => onChange(MOBILITY_LEVELS[Number(e.target.value)].id)}
      />
      <div className="mt-3 grid grid-cols-4 gap-1 text-center text-xs">
        {MOBILITY_LEVELS.map((l) => (
          <button key={l.id} type="button" onClick={() => onChange(l.id)}
            className={value === l.id ? "font-semibold text-primary" : "text-muted-foreground"}>{l.label}</button>
        ))}
      </div>
      <p className="mt-3 text-xs text-muted-foreground" data-testid="mobility-hint">
        {cur.hint}
        {!hasAnchor && (value === "street" || value === "neighbourhood") ? " Set “I'm near…” on the Quests tab so the app can check it." : ""}
      </p>
    </div>
  );
}
