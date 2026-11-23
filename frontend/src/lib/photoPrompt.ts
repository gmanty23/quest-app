/** The generic BeReal prompt, for a step that has none (missions written before DECISIONS #120). */
export const DEFAULT_PROMPT = "What this step looks like right now, then your reaction";

/**
 * A step's prompt split into the two shots: "The smoke curling up, then your face mid-wish" →
 * { scene: "The smoke curling up", selfie: "your face mid-wish" }. Without ", then", the selfie cue is generic.
 */
export function splitPrompt(prompt: string | null | undefined): { scene: string; selfie: string } {
  const p = (prompt ?? "").trim() || DEFAULT_PROMPT;
  const m = p.match(/^(.*?)[,;:]?\s+(?:and\s+)?then\s+(.+)$/i);
  if (!m) return { scene: p, selfie: "your reaction" };
  return { scene: m[1].trim(), selfie: m[2].trim().replace(/[.!]+$/, "") };
}
