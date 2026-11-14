import { describe, expect, it } from "vitest";
import { appendCompletedMission, initialCompletedMissions, journalMissions, pinnedMissions, togglePinned } from "./passport-state";
import { QUESTS } from "./quest-state";

describe("Passport memories", () => {
  it("starts with seven Florence memories and two past-trip showcase badges", () => {
    expect(journalMissions(initialCompletedMissions).map((entry) => entry.title)).toEqual(["The Assassin's Vendetta", "Michelangelo Graffiti", "Student Lunch", "The Boar", "The Plague Windows", "Sunset View", "The Party"]);
    expect(initialCompletedMissions).toHaveLength(9);
    expect(initialCompletedMissions.every((entry) => Boolean(entry.badgeImage))).toBe(true);
  });
  it("keeps the exact Student Lunch note and a separate photo from its badge", () => {
    const student = initialCompletedMissions.find((entry) => entry.title === "Student Lunch");
    expect(student?.note).toBe("Found some architecture students eating by the library! Poll results: 3 for Fiorentina, 1 for Juventus. They told me to check out the old hospital arches.");
    expect(student?.image).toContain("student_lunch.jpg");
    expect(student?.badgeImage).toContain("student_badge.jpg");
  });
  it("adds a finished quest unpinned without losing past memories or its reflection", () => {
    const quest = QUESTS[0];
    if (!quest) throw new Error("Missing fixture");
    const result = appendCompletedMission(initialCompletedMissions, quest, { note: "Found Ezio’s route!", rating: 4, photoAdded: true });
    expect(result).toHaveLength(10);
    expect(result.slice(0, 9)).toEqual(initialCompletedMissions);
    expect(result[9]).toMatchObject({ id: "q1", city: "Florence", stampIcon: "sword", note: "Found Ezio’s route!", rating: 4, photoAdded: true, pinned: false });
    expect(initialCompletedMissions).toHaveLength(9);
  });
  it("does not duplicate a saved completion", () => {
    const quest = QUESTS[0];
    if (!quest) throw new Error("Missing fixture");
    const reflection = { note: "", rating: 0, photoAdded: false };
    const saved = appendCompletedMission(initialCompletedMissions, quest, reflection);
    expect(appendCompletedMission(saved, quest, reflection)).toBe(saved);
  });
});

describe("Trophy case pinning", () => {
  it("toggles a memory's pinned flag without touching the others", () => {
    const unpinned = togglePinned(initialCompletedMissions, "past-kyoto");
    expect(unpinned.find((entry) => entry.id === "past-kyoto")?.pinned).toBe(false);
    expect(unpinned.find((entry) => entry.id === "past-florence")?.pinned).toBe(true);
    expect(togglePinned(unpinned, "past-kyoto").find((entry) => entry.id === "past-kyoto")?.pinned).toBe(true);
  });
  it("showcase only lists pinned memories", () => {
    const mixed = togglePinned(initialCompletedMissions, "past-coruna");
    expect(pinnedMissions(mixed).map((entry) => entry.id)).toEqual(["past-florence", "past-kyoto"]);
    expect(pinnedMissions(initialCompletedMissions)).toHaveLength(3);
  });
});

describe("Florence journal", () => {
  it("journal shows only Florence memories; Kyoto and A Coruña badges live in the showcase", () => {
    expect(journalMissions(initialCompletedMissions).map((entry) => entry.city)).toEqual(Array(7).fill("Florence"));
    expect(pinnedMissions(initialCompletedMissions).map((entry) => entry.city)).toEqual(["Florence", "Kyoto", "A Coruña"]);
  });
  it("a newly completed quest joins both the journal and, when pinned, the showcase", () => {
    const quest = QUESTS[0];
    if (!quest) throw new Error("Missing fixture");
    const saved = appendCompletedMission(initialCompletedMissions, quest, { note: "Found Ezio’s route!", rating: 4, photoAdded: true });
    expect(journalMissions(saved).map((entry) => entry.id)).toEqual([...journalMissions(initialCompletedMissions).map((entry) => entry.id), "q1"]);
    const pinned = togglePinned(saved, "q1");
    expect(pinnedMissions(pinned).map((entry) => entry.id)).toEqual(["past-florence", "past-kyoto", "past-coruna", "q1"]);
  });
});
