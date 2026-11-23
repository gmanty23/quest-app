import { describe, expect, it } from "vitest";
import { learnerLabel } from "./format";

describe("learnerLabel", () => {
  it.each([
    ["random", "random (control)"],
    ["static", "static prior (control)"],
    ["al_thompson", "active learning: Thompson"],
    ["chain_of_thoughts", "chain of thoughts"],
    ["bandit", "bandit"],
  ])("%s → %s", (id, label) => {
    expect(learnerLabel(id)).toBe(label);
  });
});
