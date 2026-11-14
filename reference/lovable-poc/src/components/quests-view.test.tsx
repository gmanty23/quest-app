import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QuestsView } from "./quests-view";
import { initialQuestState, questReducer, TRIVIA_SUBQUEST } from "@/lib/quest-state";

afterEach(cleanup);

describe("quest header compatibility", () => {
  const props = { state: initialQuestState, dispatch: vi.fn(), mode: "discovery" as const, setMode: vi.fn() };
  it("does not crash when a preview update still supplies an element header", () => {
    expect(() => render(<QuestsView {...props} header={<header />} />)).not.toThrow();
  });
  it("passes the discovery control to a header function", () => {
    const header = vi.fn((action) => <header>{action}</header>);
    render(<QuestsView {...props} header={header} />);
    expect(header).toHaveBeenCalled();
    expect(header.mock.calls[0]?.[0]).toBeDefined();
  });
  it("does not crash with an empty header", () => {
    expect(() => render(<QuestsView {...props} header={undefined} />)).not.toThrow();
  });
  it("renders retained legacy preview state without a missing-array crash", () => {
    const accepted = initialQuestState.deck.find((quest) => quest.id === "q1");
    if (!accepted) throw new Error("Missing mission");
    const legacy = { ...initialQuestState, accepted, checked: [accepted.subquests[0] ?? ""] };
    render(<QuestsView {...props} state={legacy} mode="active" header={<header />} />);
    expect(screen.getByRole("heading", { name: "The Assassin’s Vendetta" })).toBeInTheDocument();
    expect(screen.getAllByRole("checkbox")[0]).toHaveAttribute("aria-checked", "true");
  });
});

describe("multiple mission cards", () => {
  const state = questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "accept", id: "q3" });
  it("targets abandonment and checklist actions to the individual card", () => {
    const dispatch = vi.fn();
    render(<QuestsView header={<header />} state={state} dispatch={dispatch} mode="active" setMode={vi.fn()} />);
    expect(screen.getAllByRole("button", { name: "Field Notes" })).toHaveLength(2);
    const cards = screen.getAllByRole("article");
    const first = cards[0];
    const second = cards[1];
    if (!first || !second) throw new Error("Missing mission cards");
    fireEvent.click(within(second).getByRole("checkbox", { name: "Toast a stranger" }));
    expect(dispatch).toHaveBeenLastCalledWith({ type: "toggle", id: "q3", subquest: "Toast a stranger" });
    fireEvent.click(within(first).getByRole("button", { name: "Abandon Quest" }));
    expect(dispatch).toHaveBeenLastCalledWith({ type: "abandon", id: "q1" });
  });
  it("keeps mission cards spoiler-free with no photos", () => {
    render(<QuestsView header={<header />} state={state} dispatch={vi.fn()} mode="active" setMode={vi.fn()} />);
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(2);
    for (const card of cards) expect(card.querySelector("img")).toBeNull();
  });
  it("puts the mission title at the top of every card with no placeholder panel", () => {
    const topOf = (card: HTMLElement) => card.firstElementChild?.firstElementChild?.tagName;
    render(<QuestsView header={<header />} state={state} dispatch={vi.fn()} mode="active" setMode={vi.fn()} />);
    const activeCards = screen.getAllByRole("article");
    expect(activeCards).toHaveLength(2);
    for (const card of activeCards) expect(topOf(card)).toBe("H2");
    cleanup();
    render(<QuestsView header={<header />} state={initialQuestState} dispatch={vi.fn()} mode="discovery" setMode={vi.fn()} />);
    for (const card of screen.getAllByRole("article")) expect(topOf(card)).toBe("H2");
  });
  it("saves the reflection for only the selected mission", () => {
    const dispatch = vi.fn();
    const onComplete = vi.fn();
    render(<QuestsView header={<header />} state={state} dispatch={dispatch} mode="active" setMode={vi.fn()} onComplete={onComplete} />);
    const second = screen.getAllByRole("article")[1];
    if (!second) throw new Error("Missing second mission");
    fireEvent.click(within(second).getByRole("button", { name: "Complete Mission" }));
    fireEvent.click(screen.getByRole("button", { name: "Save to Passport" }));
    expect(onComplete).toHaveBeenCalledTimes(1);
    expect(onComplete.mock.calls[0]?.[0].id).toBe("q3");
    expect(dispatch).toHaveBeenLastCalledWith({ type: "complete", id: "q3" });
  });
});

describe("combined mission map", () => {
  const state = questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "accept", id: "q3" });
  it("shows five discovery missions and both accepted missions, opening details without accepting again", () => {
    const dispatch = vi.fn();
    const setMode = vi.fn();
    render(<QuestsView header={<header />} state={state} dispatch={dispatch} mode="discovery" setMode={setMode} />);
    fireEvent.click(screen.getByRole("button", { name: "Map View" }));
    expect(screen.getAllByRole("button", { name: /^Preview discovery mission:/ })).toHaveLength(5);
    expect(screen.getAllByRole("button", { name: /^Preview active mission:/ })).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Preview active mission: The Assassin’s Vendetta" }));
    const preview = screen.getByRole("dialog", { name: "Quest preview" });
    expect(within(preview).queryByRole("button", { name: "Accept Mission" })).not.toBeInTheDocument();
    expect(within(preview).queryByRole("button", { name: "Decline" })).not.toBeInTheDocument();
    fireEvent.click(within(preview).getByRole("button", { name: "View Mission Details" }));
    expect(setMode).toHaveBeenCalledWith("active");
    expect(dispatch).not.toHaveBeenCalled();
  });
  it("keeps discovery preview actions targeted to the selected mission", () => {
    const dispatch = vi.fn();
    render(<QuestsView header={<header />} state={state} dispatch={dispatch} mode="discovery" setMode={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Map View" }));
    const quest = state.deck[0];
    if (!quest) throw new Error("Missing discovery quest");
    fireEvent.click(screen.getByRole("button", { name: `Preview discovery mission: ${quest.title}` }));
    const preview = screen.getByRole("dialog", { name: "Quest preview" });
    expect(preview.querySelector("img")).toBeNull();
    expect(within(preview).queryByRole("button", { name: "View Mission Details" })).not.toBeInTheDocument();
    fireEvent.click(within(preview).getByRole("button", { name: "Decline" }));
    expect(dispatch).toHaveBeenCalledWith({ type: "decline", id: quest.id });
});

describe("story and context", () => {
  const state = questReducer(questReducer(initialQuestState, { type: "accept", id: "q1" }), { type: "accept", id: "q3" });
  it("stays collapsed until opened, then expands only the selected card", () => {
    render(<QuestsView header={<header />} state={state} dispatch={vi.fn()} mode="active" setMode={vi.fn()} />);
    expect(screen.queryByText(/Pazzi Conspiracy/i)).not.toBeInTheDocument();
    const first = screen.getAllByRole("article")[0];
    const second = screen.getAllByRole("article")[1];
    if (!first || !second) throw new Error("Missing mission cards");
    fireEvent.click(within(first).getByRole("button", { name: "Story & Context" }));
    expect(within(first).getByText(/Pazzi Conspiracy/i)).toBeInTheDocument();
    expect(within(second).getByRole("button", { name: "Story & Context" })).toHaveAttribute("aria-expanded", "false");
  });
  it("collapses again on a second tap", () => {
    render(<QuestsView header={<header />} state={state} dispatch={vi.fn()} mode="active" setMode={vi.fn()} />);
    const first = screen.getAllByRole("article")[0];
    if (!first) throw new Error("Missing mission card");
    const toggle = within(first).getByRole("button", { name: "Story & Context" });
    fireEvent.click(toggle);
    expect(within(first).getByText(/Pazzi Conspiracy/i)).toBeInTheDocument();
    fireEvent.click(toggle);
    expect(within(first).queryByText(/Pazzi Conspiracy/i)).not.toBeInTheDocument();
  });
});
});

describe("presentation interactions", () => {
  it("records the graffiti trivia in only its quest progress", () => {
    const dispatch = vi.fn();
    const state = questReducer(initialQuestState, { type: "accept", id: "q2" });
    render(<QuestsView header={<header />} state={state} dispatch={dispatch} mode="active" setMode={vi.fn()} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Trivia answer" }), { target: { value: "a debtor" } });
    expect(dispatch).toHaveBeenCalledWith({ type: "toggle", id: "q2", subquest: TRIVIA_SUBQUEST });
  });
  it("notifies only once all graffiti objectives are checked, without completing the quest", () => {
    const dispatch = vi.fn();
    let state = questReducer(initialQuestState, { type: "accept", id: "q2" });
    const props = { header: <header />, dispatch, mode: "active" as const, setMode: vi.fn() };
    const view = render(<QuestsView {...props} state={state} />);
    expect(screen.queryByRole("status")).toBeNull();
    state = questReducer(state, { type: "toggle", id: "q2", subquest: TRIVIA_SUBQUEST });
    view.rerender(<QuestsView {...props} state={state} />);
    expect(screen.queryByRole("status")).toBeNull();
    state = questReducer(state, { type: "toggle", id: "q2", subquest: "Mimic the expression for a selfie" });
    view.rerender(<QuestsView {...props} state={state} />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(dispatch).not.toHaveBeenCalled();
  });
  it("replaces the fourth Replan choice with an input and keeps other choices available", () => {
    render(<QuestsView header={<header />} state={initialQuestState} dispatch={vi.fn()} mode="discovery" setMode={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Replan" }));
    fireEvent.click(screen.getByRole("button", { name: "Add another reason..." }));
    expect(screen.getByRole("textbox", { name: "Another replan reason" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Raining/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add another reason..." })).toBeNull();
  });
});
