import { describe, expect, it } from "vitest";
import { questMapPosition } from "./quest-map-state";
import { initialQuestState, questReducer, QUESTS, REFRESH_DELAY_MS } from "./quest-state";

describe("discovery synchronization", () => {
  it("starts with the presentation quests in the requested order, not rain quests", () => {
    expect(initialQuestState.deck.map((quest) => quest.id)).toEqual(["q7", "q1", "q2", "q4", "q5"]);
  });
  it("refresh waits one second", () => {
    expect(REFRESH_DELAY_MS).toBe(1000);
  });
  it("refresh replaces all five quests and their pin coordinates", () => {
    const refreshed = questReducer(initialQuestState, { type: "refresh" });
    const before = initialQuestState.deck.map((quest) => JSON.stringify(questMapPosition(quest.id)));
    expect(refreshed.deck).toHaveLength(5);
    expect(refreshed.deck.map((quest) => quest.id)).toEqual(["q3", "q6", "q8", "q9", "q10"]);
    for (const quest of refreshed.deck) expect(before).not.toContain(JSON.stringify(questMapPosition(quest.id)));
  });
  it("each quest has distinct coordinates that stay attached after reordering", () => {
    expect(new Set(QUESTS.map((quest) => JSON.stringify(questMapPosition(quest.id)))).size).toBe(17);
    const shuffled = questReducer(initialQuestState, { type: "shuffle", id: "q1" });
    expect(shuffled.deck[4]?.id).toBe("q1");
    expect(questMapPosition(shuffled.deck[4]?.id ?? "")).toEqual({ x: 25, y: 22 });
  });
});