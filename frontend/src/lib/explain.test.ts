import { describe, expect, it } from "vitest";
import { GLOSSARY, confidenceDots, confidenceWords, likingPercent, likingPosition, likingWords, sigmoid } from "./explain";

describe("likingWords", () => {
  it.each([[2, "Loves it"], [1.2, "Loves it"], [0.8, "Likes it"], [0.5, "Likes it"], [0.2, "Leaning yes"], [0, "Not sure yet"], [-0.1, "Not sure yet"],
    [-0.3, "Leaning no"], [-0.5, "Avoids it"], [-1, "Avoids it"], [-2, "Avoids it"]])("θ %s → %s", (theta, words) => {
    expect(likingWords(theta)).toBe(words);
  });
});

describe("likingPercent / likingPosition (σ(θ) values from the spec)", () => {
  it("matches σ(0.8)=0.69, σ(0.6)=0.6457, σ(1.0)=0.7311, σ(1.1)=0.7503 and σ(0)=0.5", () => {
    expect([0.8, 0.6, 1.0, 1.1, 0].map(likingPercent)).toEqual([69, 65, 73, 75, 50]);
    expect(sigmoid(-5) + sigmoid(5)).toBeCloseTo(1);
  });
  it("puts θ on a −2…+2 bar and clamps", () => {
    expect([-2, 0, 2, -5, 5].map(likingPosition)).toEqual([0, 50, 100, 0, 100]);
  });
});

describe("confidence", () => {
  it("is empty at v = 1 (no evidence) and fills as v grows, capped at 5 dots", () => {
    expect([1, 1.5, 2, 4, 9, 16, 100, 10000].map(confidenceDots)).toEqual([0, 1, 1, 3, 3, 4, 5, 5]);
    expect([0, -3, NaN].map(confidenceDots)).toEqual([0, 0, 0]);
  });
  it("has words for each level", () => {
    expect([0, 1, 2, 3, 4, 5].map(confidenceWords)).toEqual(["No evidence yet", "Low confidence", "Low confidence", "Medium confidence", "High confidence", "High confidence"]);
  });
});

it("the glossary explains every term the drawer uses", () => {
  const terms = GLOSSARY.map((g) => g.term).join(" ");
  for (const w of ["Liking", "σ(θ)", "Confidence", "Declines in a row", "Sent to the AI"]) expect(terms).toContain(w);
  expect(GLOSSARY.every((g) => g.plain.length > 20)).toBe(true);
});

// ---- Why this quest? / interest info
import { aboutBubble, whyThisQuest } from "./explain";
import { makeBubble, makeCard, makeTrip } from "@/test/fixtures";

const NAMES = { b_night_markets: "Night Markets", b_museum_days: "Museum Days" };

describe("whyThisQuest", () => {
  it("explains an exploit card as a safe bet and a probe card as a test", () => {
    const trip = makeTrip();
    expect(whyThisQuest(makeCard(1), trip, NAMES, undefined, "passthrough").role).toMatch(/safe bet/);
    const probe = whyThisQuest(makeCard(4), trip, NAMES, undefined, "passthrough");
    expect(probe.role).toMatch(/test/);
    expect(probe.interests).toEqual(["Museum Days"]);
    expect(whyThisQuest(makeCard(1), trip, {}, undefined, "passthrough").interests).toEqual(["night markets"]);  // falls back to the id
  });

  it("checks the social battery with level names", () => {
    const c = makeCard(1);
    c.candidate.social_level = 3;
    const ok = whyThisQuest(c, makeTrip({ social_battery: 3 }), NAMES, undefined, "passthrough").checks[0];
    expect(ok).toEqual({ ok: true, text: "Fits your social battery (needs level 3 Connector, you chose 3 Connector)" });
    expect(whyThisQuest(c, makeTrip({ social_battery: 1 }), NAMES, undefined, "passthrough").checks[0].ok).toBe(false);
  });

  it("raining: indoor is fine, outdoor is flagged; without raining it only says indoor/outdoor", () => {
    const indoor = makeCard(1);
    indoor.candidate.indoor = true;
    const raining = makeTrip({ session_constraints: [{ text: "Raining", kind: "raining" }] });
    expect(whyThisQuest(indoor, raining, NAMES, undefined, "p").checks[1]).toEqual({ ok: true, text: "Indoor, so fine while it's raining" });
    const outdoor = makeCard(2);
    outdoor.candidate.indoor = false;
    expect(whyThisQuest(outdoor, raining, NAMES, undefined, "p").checks[1].ok).toBe(false);
    expect(whyThisQuest(outdoor, makeTrip(), NAMES, undefined, "p").checks[1].text).toBe("An outdoor quest");
  });

  it("budget-only days check the cost level", () => {
    const trip = makeTrip({ session_constraints: [{ text: "cheap", kind: "budget_only" }] });
    const c = makeCard(1);
    c.candidate.cost_tier = "mid";
    const checks = whyThisQuest(c, trip, NAMES, undefined, "p").checks;
    expect(checks.find((x) => x.text.startsWith("Within your budget-only day"))).toEqual({ ok: false, text: "Within your budget-only day (cost level: mid)" });
    c.candidate.cost_tier = "free";
    expect(whyThisQuest(c, trip, NAMES, undefined, "p").checks.find((x) => x.text.startsWith("Within"))?.ok).toBe(true);
    expect(whyThisQuest(c, makeTrip(), NAMES, undefined, "p").checks.some((x) => x.text.startsWith("Within"))).toBe(false);
  });

  it("names the real place and where it came from", () => {
    const text = whyThisQuest(makeCard(1), makeTrip(), NAMES, { source: "landmark" }, "p").checks.map((c) => c.text).join("\n");
    expect(text).toContain("A real place on the map: OSM 1 (found via the built-in landmark list)");
    expect(text).toContain("A place you haven't seen on a board before");
  });

  it("distance: from the anchor, with the tired limit; without an anchor it says it was not checked", () => {
    const c = makeCard(1);
    c.candidate.distance_km = 0.42;
    const trip = makeTrip({ anchor: { lat: 0, lng: 0, label: "Taipei 101" }, session_constraints: [{ text: "Tired", kind: "tired" }] });
    const d = whyThisQuest(c, trip, NAMES, undefined, "p").checks.find((x) => x.text.includes("km from"))!;
    expect(d).toEqual({ ok: true, text: "0.4 km from Taipei 101 (within the 1.0 km limit for a tired / too-far day)" });
    c.candidate.distance_km = 2.2;
    expect(whyThisQuest(c, trip, NAMES, undefined, "p").checks.find((x) => x.text.includes("km from"))?.ok).toBe(false);
    const none = makeCard(2);
    none.candidate.distance_km = null;
    expect(whyThisQuest(none, makeTrip(), NAMES, undefined, "p").checks.find((x) => x.text.startsWith("Distance not checked"))).toBeTruthy();
  });

  it("fit estimate: honest about the placeholder, labels a real value as an estimate", () => {
    expect(whyThisQuest(makeCard(1, { p: null }), makeTrip(), NAMES, undefined, "passthrough").estimate)
      .toBe("No fit estimate yet: the “passthrough” learner is a placeholder that does not predict anything. A learning method will fill this in.");
    expect(whyThisQuest(makeCard(1, { p: null }), makeTrip(), NAMES, undefined, "bandit").estimate).toBe("No fit estimate yet: the “bandit” learner gave no estimate for this quest.");
    expect(whyThisQuest(makeCard(1, { p: 0.734 }), makeTrip(), NAMES, undefined, "bandit").estimate)
      .toBe("The “bandit” learner estimates a 73% fit. It is an estimate, not a calibrated probability.");
    expect(whyThisQuest(makeCard(1, { p: 0.6 }), makeTrip(), NAMES, undefined, "chain_of_thoughts").estimate)
      .toBe("The “chain of thoughts” learner estimates a 60% fit. It is an estimate, not a calibrated probability.");
  });
});

describe("aboutBubble", () => {
  const lines = (b: ReturnType<typeof makeBubble>, o: Partial<Parameters<typeof aboutBubble>[1]> = {}) => aboutBubble(b, { sent: false, names: NAMES, ...o });

  it("says where a typed interest came from and how much it is liked", () => {
    const l = lines(makeBubble("b_night_markets", "Night Markets"), { sent: true, themeLabel: "Nightlife & Social" });
    expect(l[0]).toBe("You told the guide about this interest.");
    expect(l).toContain("Liking: likes it (69% fit estimate).");
    expect(l).toContain("No evidence yet: no learning method has adjusted it yet.");
    expect(l).toContain("It was part of the last request to the quest-writing AI.");
    expect(l.at(-1)).toBe("Shown under “Nightlife & Social”: only to keep the screen tidy.");
  });

  it("suggestions explain Keep / drop and the 'because'", () => {
    const b = makeBubble("b_x", "Night Clubs", { status: "suggested", theta: 0, origin: "ai_inferred", because: "Because you like Night Markets", related_to: ["b_night_markets"] });
    const l = lines(b);
    expect(l[0]).toBe("The guide suggested this interest.");
    expect(l).toContain("Because you like Night Markets.");
    expect(l).toContain("It is only a suggestion: press ✓ to keep it, or × to drop it from this trip.");
    expect(l).toContain("It was not part of the last request to the quest-writing AI.");
    expect(l.some((x) => x.startsWith("Related to:"))).toBe(false);  // the because-line already says it
  });

  it("wildcards, avoided interests, aliases and related interests", () => {
    expect(lines(makeBubble("b_w", "Hot Springs", { origin: "wildcard_probe", status: "suggested" }))[0]).toBe("It came from a “Something new” card you answered.");
    expect(lines(makeBubble("b_h", "Hot Springs", { origin: "wildcard_probe", status: "suggested", probe_hold: true })))
      .toContain("You said you weren't interested, so the guide keeps it as a note and won't test it again for now.");
    expect(lines(makeBubble("b_a", "Avoid Crowds", { status: "avoided", theta: -1 }))).toContain("The guide will not write quests about this. Restore it to undo that.");
    expect(lines(makeBubble("b_n", "Night Markets", { aliases: ["Evening Markets"] }))).toContain("Also called: Evening Markets.");
    expect(lines(makeBubble("b_r", "X", { related_to: ["b_museum_days", "b_gone"] }))).toContain("Related to: Museum Days.");
  });

  it("shows confidence in words once there is evidence", () => {
    expect(lines(makeBubble("b_n", "Night Markets", { v: 16 }))).toContain("High confidence.");
  });
});
