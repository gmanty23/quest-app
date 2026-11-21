export type Adaptability = "rigid" | "balanced" | "flexible";

export const ADAPTABILITY_LEVELS: { value: Adaptability; label: string }[] = [
  { value: "rigid", label: "Steady" },
  { value: "balanced", label: "Balanced" },
  { value: "flexible", label: "Quick" },
];

/** How strongly the learning method reacts to each answer (rigid / balanced / flexible; DECISIONS #102).
 * A learner reads it from the trip (e.g. the bandit's learning rate η and exploration ν); the placeholder ignores it. */
export function AdaptabilitySlider({ value, onChange }: { value: Adaptability; onChange: (v: Adaptability) => void }) {
  const i = Math.max(0, ADAPTABILITY_LEVELS.findIndex((l) => l.value === value));
  return (
    <div className="glass rounded-3xl border border-border/60 p-5">
      <input
        type="range" min={0} max={ADAPTABILITY_LEVELS.length - 1} step={1} value={i} aria-label="How quickly should the app adapt to you?"
        aria-valuetext={ADAPTABILITY_LEVELS[i].label} className="dna-slider w-full"
        style={{ ["--dna-progress" as string]: `${(i / (ADAPTABILITY_LEVELS.length - 1)) * 100}%` }}
        onChange={(e) => onChange(ADAPTABILITY_LEVELS[Number(e.target.value)].value)}
      />
      <div className="mt-3 flex justify-between text-sm">
        {ADAPTABILITY_LEVELS.map((l) => (
          <button key={l.value} type="button" onClick={() => onChange(l.value)}
            className={value === l.value ? "font-semibold text-primary" : "text-muted-foreground"}>{l.label}</button>
        ))}
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        How much each answer changes what the app suggests next: Steady changes slowly, Quick follows your latest answers.
        The placeholder learning method ignores this.
      </p>
    </div>
  );
}
