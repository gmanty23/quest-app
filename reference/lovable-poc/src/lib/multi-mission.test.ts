import { describe, expect, it } from "vitest";
import { initialQuestState, normalizeQuestState, questReducer, type LegacyQuestState } from "./quest-state";

const twoMissions = () => questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "accept", id: "q3" });

describe("independent active missions", () => {
  it("migrates retained single-mission state without losing progress on the next action", () => {
    const accepted = initialQuestState.deck.find((quest) => quest.id === "q1");
    if (!accepted) throw new Error("Missing legacy mission");
    const legacy: LegacyQuestState = { ...initialQuestState, accepted, checked: ["Find the execution spot in Piazza della Signoria"] };
    const next = questReducer(legacy, { type: "accept", id: "q2" });
    expect(next.activeQuests.map((quest) => quest.id)).toEqual(["q1", "q2"]);
    expect(next.checked["q1"]).toEqual(["Find the execution spot in Piazza della Signoria"]);
  });
  it("migrates retained empty single-mission state into an empty mission list", () => {
    const legacy: LegacyQuestState = { ...initialQuestState, accepted: null, checked: [] };
    expect(normalizeQuestState(legacy).activeQuests).toEqual([]);
    expect(questReducer(legacy, { type: "accept", id: "q1" }).activeQuests.map((q) => q.id)).toEqual(["q1"]);
  });
  it("appends accepted quests and replenishes Discovery to five", () => {
    const state = twoMissions();
    expect(state.activeQuests.map((q) => q.id)).toEqual(["q1", "q3"]);
    expect(state.deck.map((q) => q.id)).toEqual(["q7", "q2", "q4", "q5", "q6"]);
  });
  it("tracks progress separately for each quest", () => {
    let state = twoMissions();
    state = questReducer(state, { type: "toggle", id: "q1", subquest: "Find the execution spot in Piazza della Signoria" });
    expect(state.checked["q1"]).toEqual(["Find the execution spot in Piazza della Signoria"]);
    expect(state.checked["q3"]).toEqual([]);
  });
  it("abandons only the requested quest and preserves other progress", () => {
    let state = questReducer(twoMissions(), { type: "toggle", id: "q3", subquest: "Toast a stranger" });
    state = questReducer(state, { type: "abandon", id: "q1" });
    expect(state.activeQuests.map((q) => q.id)).toEqual(["q3"]);
    expect(state.checked["q3"]).toEqual(["Toast a stranger"]);
    expect(state.checked["q1"]).toBeUndefined();
  });
  it("completes only the requested quest", () => {
    const state = questReducer(twoMissions(), { type: "complete", id: "q3" });
    expect(state.activeQuests.map((q) => q.id)).toEqual(["q1"]);
  });
  it("adds bonus subquests only to the matching active mission", () => {
    const state = questReducer(twoMissions(), { type: "moreAssassin", id: "q1" });
    expect(state.activeQuests.find((q) => q.id === "q1")?.subquests).toHaveLength(7);
    expect(state.activeQuests.find((q) => q.id === "q3")?.subquests).toHaveLength(3);
  });
  it("preserves multiple missions through refresh and rain", () => {
    const state = questReducer(questReducer(twoMissions(), { type: "refresh" }), { type: "rain" });
    expect(state.activeQuests.map((q) => q.id)).toEqual(["q1", "q3"]);
    expect(state.deck).toHaveLength(5);
  });
  it("does not duplicate an active rain quest or offer it again", () => {
    let state = questReducer(questReducer(initialQuestState, { type: "rain" }), { type: "accept", id: "q12" });
    state = questReducer(state, { type: "rain" });
    expect(state.deck.map((q) => q.id)).not.toContain("q12");
    state = questReducer(state, { type: "accept", id: "q12" });
    expect(state.activeQuests.map((q) => q.id)).toEqual(["q12"]);
  });
});