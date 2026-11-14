const LEVELS = ["Observer", "Explorer", "Connector"] as const;

/** Today's Social Battery: 1 Observer, 2 Explorer, 3 Connector. Hard filter for quests (enforced in code). */
export function BatterySlider({ value, onChange }: { value: 1 | 2 | 3; onChange: (v: 1 | 2 | 3) => void }) {
  return (
    <div className="glass rounded-3xl border border-border/60 p-5">
      <input
        type="range" min={1} max={3} step={1} value={value} aria-label="Today's social battery"
        aria-valuetext={LEVELS[value - 1]} className="dna-slider w-full"
        style={{ ["--dna-progress" as string]: `${((value - 1) / 2) * 100}%` }}
        onChange={(e) => onChange(Number(e.target.value) as 1 | 2 | 3)}
      />
      <div className="mt-3 flex justify-between text-sm">
        {LEVELS.map((l, i) => (
          <button key={l} type="button" onClick={() => onChange((i + 1) as 1 | 2 | 3)}
            className={value === i + 1 ? "font-semibold text-primary" : "text-muted-foreground"}>{l}</button>
        ))}
      </div>
    </div>
  );
}
