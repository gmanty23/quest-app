import { describe, expect, it } from "vitest";
import { ASSASSIN_EXTRAS, EXTRA_ART_STYLE, QUESTS, initialQuestState, questReducer } from "./quest-state";

describe("quest deck", () => {
  it("contains the 12 Florence quests plus the 5 rain quests", () => {
    expect(QUESTS).toHaveLength(17);
  });
  it("accepting a quest makes it the active mission", () => {
    expect(questReducer(initialQuestState, { type: "accept", id: "q2" }).activeQuests[0]?.title).toBe("The Michelangelo Graffiti");
  });
  it("shuffle moves the quest to the back of the deck", () => {
    const s = questReducer(initialQuestState, { type: "shuffle", id: "q1" });
    expect(s.deck[0]?.id).toBe("q7");
    expect(s.deck[4]?.id).toBe("q1");
  });
  it("toggles a subquest checkbox on and off", () => {
    let s = questReducer(questReducer(initialQuestState, { type: "refresh" }), { type: "accept", id: "q8" });
    s = questReducer(s, { type: "toggle", id: "q8", subquest: "Rub the snout" });
    expect(s.checked["q8"]).toEqual(["Rub the snout"]);
    s = questReducer(s, { type: "toggle", id: "q8", subquest: "Rub the snout" });
    expect(s.checked["q8"]).toEqual([]);
  });
  it("adds the Gothic altarpiece only once and only for the Uffizi quest", () => {
    let s = questReducer(initialQuestState, { type: "accept", id: "q5" });
    s = questReducer(questReducer(s, { type: "moreArt", id: "q5" }), { type: "moreArt", id: "q5" });
    expect(s.activeQuests[0]?.subquests.filter((x) => x === EXTRA_ART_STYLE)).toHaveLength(1);
    const other = questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "moreArt", id: "q5" });
    expect(other.activeQuests[0]?.subquests).not.toContain(EXTRA_ART_STYLE);
  });
  it("abandon clears the active quest", () => {
    const s = questReducer(questReducer(initialQuestState, { type: "accept", id: "q3" }), { type: "abandon", id: "q3" });
    expect(s.activeQuests).toEqual([]);
  });
  it("decline hides a card and keeps 5 on the board", () => {
    const s = questReducer(initialQuestState, { type: "decline", id: "q3" });
    expect(s.deck.find((q) => q.id === "q3")).toBeUndefined();
    expect(s.deck).toHaveLength(5);
  });
  it("shows only 5 quests at a time", () => {
    expect(initialQuestState.deck).toHaveLength(5);
  });
  it("accepting removes the card and pushes one unseen quest in", () => {
    const s = questReducer(initialQuestState, { type: "accept", id: "q2" });
    expect(s.deck.map((q) => q.id)).toEqual(["q7", "q1", "q4", "q5", "q3"]);
  });
  it("refresh swaps the 5 visible quests for new ones", () => {
    const s = questReducer(initialQuestState, { type: "refresh" });
    expect(s.deck.map((q) => q.id)).toEqual(["q3", "q6", "q8", "q9", "q10"]);
  });
  it("completed or abandoned quests never return to the board", () => {
    let s = questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "complete", id: "q1" });
    s = questReducer(questReducer(s, { type: "accept", id: "q2" }), { type: "abandon", id: "q2" });
    for (let i = 0; i < 6; i++) s = questReducer(s, { type: "refresh" });
    const ids = s.deck.map((q) => q.id);
    expect(ids).not.toContain("q1");
    expect(ids).not.toContain("q2");
  });
  it("adds the two Assassin subquests once, only for the Vendetta", () => {
    let s = questReducer(initialQuestState, { type: "accept", id: "q1" });
    s = questReducer(questReducer(s, { type: "moreAssassin", id: "q1" }), { type: "moreAssassin", id: "q1" });
    expect(s.activeQuests[0]?.subquests).toHaveLength(7);
    const o = questReducer(questReducer(initialQuestState, { type: "accept", id: "q2" }), { type: "moreAssassin", id: "q1" });
    expect(o.activeQuests[0]?.subquests).not.toContain(ASSASSIN_EXTRAS[0]);
  });
  it("complete clears the active quest", () => {
    expect(questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "complete", id: "q1" }).activeQuests).toEqual([]);
  });
  it("carries the five rain quests with their supplied tags, main mission and subquests", () => {
    expect(QUESTS.filter((q) => q.tags.includes("🌧️ Rain Safe")).map((q) => q.title)).toEqual([
      "The Gourmet Sanctuary",
      "Michelangelo’s Flowing Stairs",
      "The 1733 Time Capsule",
      "The Water Canvas",
      "The Submerged Cathedral",
    ]);
    expect(QUESTS.find((q) => q.id === "q12")?.main).toBe("Escape the rain in the Mercato Centrale.");
    expect(QUESTS.find((q) => q.id === "q14")?.subquests).toEqual([
      "Get a booth in Piazza della Repubblica",
      "Order a thick cioccolata calda",
      "Photograph the glowing carousel outside",
    ]);
    expect(QUESTS.find((q) => q.id === "q16")?.subquests).toEqual([
      "Descend into the crypt",
      "Locate the 400 AD mosaic floors",
      "Find Brunelleschi’s tomb",
    ]);
  });
  it("rain replaces the board with exactly Q12 to Q16", () => {
    const s = questReducer(initialQuestState, { type: "rain" });
    expect(s.deck.map((q) => q.id)).toEqual(["q12", "q13", "q14", "q15", "q16"]);
    expect(s.deck.every((q) => q.tags.includes("🌧️ Rain Safe"))).toBe(true);
  });
  it("rain overrides a refreshed board and still shows 5 cards", () => {
    let s = questReducer(questReducer(initialQuestState, { type: "refresh" }), { type: "decline", id: "q7" });
    s = questReducer(s, { type: "rain" });
    expect(s.deck).toHaveLength(5);
    expect(s.deck.map((q) => q.id)).toEqual(["q12", "q13", "q14", "q15", "q16"]);
  });
  it("rain leaves the active mission untouched", () => {
    let s = questReducer(initialQuestState, { type: "accept", id: "q1" });
    s = questReducer(s, { type: "rain" });
    expect(s.activeQuests[0]?.id).toBe("q1");
    expect(s.deck.map((q) => q.id)).toEqual(["q12", "q13", "q14", "q15", "q16"]);
  });
  it("rain can bring back a rain quest that was already completed", () => {
    let s = questReducer(questReducer(initialQuestState, { type: "rain" }), { type: "accept", id: "q12" });
    s = questReducer(s, { type: "complete", id: "q12" });
    s = questReducer(s, { type: "rain" });
    expect(s.deck.map((q) => q.id)).toContain("q12");
  });
});
