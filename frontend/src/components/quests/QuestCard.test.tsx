import { render, screen } from "@testing-library/react";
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

  it("expands Story & Context with the summary and the subquests", async () => {
    setup(makeCard(1));
    expect(screen.queryByText("Step A1")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Story & Context/ }));
    expect(screen.getByText("Summary 1")).toBeInTheDocument();
    expect(screen.getByText("Step A1")).toBeInTheDocument();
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
