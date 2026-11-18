import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeCard } from "@/test/fixtures";
import { QuestCard } from "./QuestCard";

const names = { b_night_markets: "Night Markets", b_museum_days: "Museum Days" };
const styles = { b_night_markets: { icon: "moon", color: "#000" }, b_museum_days: { icon: "palette", color: "#000" } };

function setup(card = makeCard(1), extra: Partial<React.ComponentProps<typeof QuestCard>> = {}) {
  const onAccept = vi.fn(), onDecline = vi.fn(), onSetAnchor = vi.fn();
  render(<QuestCard card={card} bubbleNames={names} bubbleStyles={styles} onAccept={onAccept} onDecline={onDecline} onSetAnchor={onSetAnchor} {...extra} />);
  return { onAccept, onDecline, onSetAnchor };
}

describe("QuestCard", () => {
  it("says there is no estimate when the learner gives none (p = null)", () => {
    setup(makeCard(1, { p: null }));
    expect(screen.getByTestId("fit")).toHaveTextContent("No estimate (no learning method selected)");
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
  });

  it("labels a real estimate as a fit estimate, not a probability", () => {
    setup(makeCard(1, { p: 0.734 }));
    expect(screen.getByTestId("fit")).toHaveTextContent("Fit estimate 73%");
    expect(screen.getByTestId("fit")).toHaveAttribute("title", expect.stringContaining("not a calibrated probability"));
  });

  it("shows the role, the Because / Testing badge and the bubble chips", () => {
    setup(makeCard(1));
    expect(screen.getByTestId("role")).toHaveTextContent("exploit");
    expect(screen.getByTestId("why")).toHaveTextContent("Because: Night Markets");
    expect(screen.getByText("Night Markets", { selector: "span" })).toBeInTheDocument();
    setup(makeCard(4));
    expect(screen.getAllByTestId("why")[1]).toHaveTextContent("Testing: Museum Days");
  });

  it("styles the wildcard as 'Something new' with its new interest and no bubble chips", () => {
    setup(makeCard(6));
    expect(screen.getByTestId("role")).toHaveTextContent("Something new");
    expect(screen.getByTestId("why")).toHaveTextContent("A test of a new idea: Hot Springs");
    expect(screen.getByTestId("new-tag")).toHaveTextContent("Hot Springs · new");
    expect(screen.getByRole("article")).toHaveClass("border-dashed");
  });

  it("asks you to set where you are until there is a distance", async () => {
    const { onSetAnchor } = setup(makeCard(1));
    await userEvent.click(screen.getByRole("button", { name: /Set where you are/ }));
    expect(onSetAnchor).toHaveBeenCalled();
    const c = makeCard(2);
    c.candidate.distance_km = 0.42;
    setup(c, { anchorLabel: "Taipei 101" });
    expect(screen.getByText(/0.4 km from Taipei 101/)).toBeInTheDocument();
  });

  it("expands Story & mission with the lore, the mission and the subquests, marked as AI-written", async () => {
    setup(makeCard(1));
    expect(screen.queryByText("Lore 1")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Story & mission/ }));
    expect(screen.getByText("Lore 1")).toBeInTheDocument();
    expect(screen.getByText("Step A1")).toBeInTheDocument();
    expect(screen.getByTestId("ai-written")).toHaveTextContent("Written by the AI guide");
  });

  it("a short card shows its hook and writes the full mission only when opened", async () => {
    const short = makeCard(1);
    short.candidate = { ...short.candidate, has_details: false, lore: "", main_mission: "", subquests: [], field_notes: [] };
    let resolve: () => void = () => {};
    const loadDetails = vi.fn(() => new Promise<void>((r) => { resolve = r; }));
    setup(short, { loadDetails });
    expect(screen.getByTestId("hook")).toHaveTextContent("Hook 1");
    expect(screen.queryByText(/Main Mission/)).not.toBeInTheDocument();
    expect(loadDetails).not.toHaveBeenCalled(); // nothing is written until you open it
    await userEvent.click(screen.getByRole("button", { name: /Story & mission/ }));
    expect(loadDetails).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status", { name: "Writing the full mission" })).toBeInTheDocument();
    resolve();
    await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  });

  it("says when the mission could not be written and offers to try again", async () => {
    const short = makeCard(1);
    short.candidate = { ...short.candidate, has_details: false, main_mission: "" };
    const loadDetails = vi.fn().mockRejectedValueOnce(new Error("LLM budget of $5.00 reached; raise LLM_BUDGET_USD in backend/.env"))
      .mockResolvedValueOnce(undefined);
    setup(short, { loadDetails });
    await userEvent.click(screen.getByRole("button", { name: /Story & mission/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("LLM budget of $5.00 reached");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(loadDetails).toHaveBeenCalledTimes(2);
  });

  it("calls Accept and Decline", async () => {
    const { onAccept, onDecline } = setup(makeCard(1));
    await userEvent.click(screen.getByRole("button", { name: /Accept Mission/ }));
    await userEvent.click(screen.getByRole("button", { name: /Decline/ }));
    expect(onAccept).toHaveBeenCalledTimes(1);
    expect(onDecline).toHaveBeenCalledTimes(1);
  });
});

describe("QuestCard: Why this quest?", () => {
  it("shows an info button only when a handler is given, and calls it", async () => {
    const { onSetAnchor } = setup(makeCard(1));  // no onWhy
    expect(onSetAnchor).toBeDefined();
    expect(screen.queryByRole("button", { name: "Why this quest?" })).not.toBeInTheDocument();
    const onWhy = vi.fn();
    setup(makeCard(2), { onWhy });
    await userEvent.click(screen.getByRole("button", { name: "Why this quest?" }));
    expect(onWhy).toHaveBeenCalledTimes(1);
  });
});
