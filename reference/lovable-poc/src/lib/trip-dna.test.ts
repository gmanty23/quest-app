import { describe, expect, it } from "vitest";
import { INITIAL_DNA_PILLS, VOICE_INTERESTS, VOICE_TRANSCRIPT } from "./trip-dna";
import { QUESTS } from "./quest-state";

describe("presentation defaults", () => {
  it("offers four initial removable preferences", () => {
    expect(INITIAL_DNA_PILLS).toHaveLength(4);
    expect(new Set(INITIAL_DNA_PILLS).size).toBe(4);
  });
  it("voice inference includes architecture, AC2, soccer, and avoiding tourist traps", () => {
    expect(VOICE_INTERESTS).toEqual(["Renaissance Architecture", "AC2 Locations", "Soccer & Local Teams", "Avoid Tourist Traps"]);
    expect(VOICE_TRANSCRIPT).toContain("soccer");
  });
  it("makes the later nightlife quest available with the requested mission", () => {
    expect(QUESTS.find((quest) => quest.id === "q17")).toMatchObject({ title: "Party like a Florentine", main: "Experience the local nightlife away from the tourist traps." });
  });
  it("gives Student Lunch football, selfie, and architecture objectives", () => {
    expect(QUESTS.find((quest) => quest.id === "q6")?.subquests).toEqual([
      "Buy a schiacciata and find a permitted lunch spot near the library",
      "Introduce yourself to students and ask what they are studying",
      "Run a soccer poll: ask locals their favorite Serie A team",
      "Take a selfie with the students (ask permission first)",
      "Ask for their favorite hidden architecture spot",
    ]);
  });
});