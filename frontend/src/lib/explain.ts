/** Plain-language helpers for Developer Mode and the "Why?" sheets. They only RE-WORD numbers the backend already has. */

export const sigmoid = (x: number) => 1 / (1 + Math.exp(-x));

/** θ in [-2, 2] as words. */
export function likingWords(theta: number): string {
  if (theta >= 1.2) return "Loves it";
  if (theta >= 0.5) return "Likes it";
  if (theta >= 0.15) return "Leaning yes";
  if (theta > -0.15) return "Not sure yet";
  if (theta > -0.5) return "Leaning no";
  return "Avoids it";
}

/** σ(θ) as a whole percent: the model's fit estimate for this interest (not a calibrated probability). */
export const likingPercent = (theta: number) => Math.round(sigmoid(theta) * 100);

/** Position of θ on a bar from -2 (left) to +2 (right), 0..100. */
export const likingPosition = (theta: number) => Math.max(0, Math.min(100, ((theta + 2) / 4) * 100));

/** v (evidence) → 0..5 filled dots. v = 1 is "no evidence yet" (0 dots); more evidence fills the meter (1 - 1/√v). */
export function confidenceDots(v: number): number {
  if (!(v > 0)) return 0;
  return Math.max(0, Math.min(5, Math.round(5 * (1 - 1 / Math.sqrt(v)))));
}

export function confidenceWords(dots: number): string {
  if (dots <= 0) return "No evidence yet";
  if (dots <= 2) return "Low confidence";
  if (dots === 3) return "Medium confidence";
  return "High confidence";
}

export const SOURCE_WORDS: Record<string, string> = {
  landmark: "the built-in landmark list",
  nominatim: "an OpenStreetMap search",
  cache: "an earlier saved lookup",
};

export const STATUS_WORDS: Record<string, string> = { active: "Active", suggested: "Suggested", avoided: "Avoided" };

export const ORIGIN_WORDS: Record<string, string> = {
  user_explicit: "you typed it",
  ai_inferred: "the guide suggested it",
  wildcard_probe: "a new idea the guide is testing",
};

export const GLOSSARY: { term: string; plain: string }[] = [
  { term: "Liking (θ)", plain: "How much the app thinks you like this interest, from −2 (avoid) to +2 (love). It only moves when you Keep, Restore, type or drop an interest, because the placeholder learner does not learn." },
  { term: "Fit estimate (σ(θ))", plain: "The same number as a percentage. It is an estimate, not a calibrated probability." },
  { term: "Confidence (v)", plain: "How much evidence backs the liking. It starts empty; a learning method fills it as you accept, decline and rate quests." },
  { term: "Declines in a row (d)", plain: "How many times in a row you said 'not interested' to a quest built only on this interest. A learner can use it to stop suggesting it." },
  { term: "Sent to the AI", plain: "This interest was in the last request the app made to the quest-writing AI (3 favourites + 2 to test)." },
];
