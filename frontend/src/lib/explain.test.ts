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
