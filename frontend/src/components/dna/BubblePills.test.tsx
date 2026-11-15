import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeBubble, THEMES } from "@/test/fixtures";
import { BubblePills } from "./BubblePills";

const styles = { b_a: { icon: "moon", color: "#000" }, b_b: { icon: "coffee", color: "#000" } };

function setup(bubbles = [
  makeBubble("b_a", "Night Markets", { theme: "nightlife" }),
  makeBubble("b_s", "Night Clubs", { theme: "nightlife", status: "suggested", theta: 0, because: "Because you like Night Markets", origin: "ai_inferred" }),
  makeBubble("b_c", "Quiet Cafés", { theme: "food" }),
  makeBubble("b_x", "Avoid Tourist Traps", { theme: "other", status: "avoided", theta: -1 }),
]) {
  const onAction = vi.fn();
  render(<BubblePills bubbles={bubbles} themes={THEMES} styles={styles} isNew={(b) => b.id === "b_s"} onAction={onAction} />);
  return onAction;
}

describe("BubblePills", () => {
  it("groups bubbles by theme in the fixed theme order and hides empty themes", () => {
    setup();
    const sections = screen.getAllByRole("region").map((r) => r.getAttribute("data-theme"));
    expect(sections).toEqual(["food", "nightlife", "other"]);  // THEMES order: food before nightlife before other
    expect(screen.queryByRole("region", { name: "Wellness & Relax" })).not.toBeInTheDocument();
  });

  it("inside a theme: active first, then suggestions (dashed) with their Because line, then avoided", () => {
    setup([
      makeBubble("b_s", "Night Clubs", { theme: "nightlife", status: "suggested", because: "Because you like Night Markets", origin: "ai_inferred" }),
      makeBubble("b_z", "Zzz", { theme: "nightlife", status: "avoided" }),
      makeBubble("b_a", "Night Markets", { theme: "nightlife" }),
    ]);
    const items = within(screen.getByRole("region", { name: "Nightlife & Social" })).getAllByRole("listitem");
    expect(items.map((li) => li.getAttribute("data-status"))).toEqual(["active", "suggested", "avoided"]);
    expect(within(items[1]).getByTestId("because")).toHaveTextContent("Because you like Night Markets");
    expect(within(items[0]).queryByTestId("because")).not.toBeInTheDocument();  // only suggestions explain themselves
  });

  it("counts the suggestions to review and marks new ones", () => {
    setup();
    expect(screen.getByTestId("suggestion-count")).toHaveTextContent("1 suggestion to review");
    expect(screen.getByText("new")).toBeInTheDocument();
  });

  it("no counter when there is nothing to review", () => {
    setup([makeBubble("b_a", "Night Markets", { theme: "nightlife" })]);
    expect(screen.queryByTestId("suggestion-count")).not.toBeInTheDocument();
  });

  it("a section can be collapsed and expanded; nothing is removed", async () => {
    setup();
    const header = screen.getByRole("button", { name: /Nightlife & Social/ });
    expect(screen.getByText("Night Clubs")).toBeInTheDocument();
    await userEvent.click(header);
    expect(screen.queryByText("Night Clubs")).not.toBeInTheDocument();
    expect(header).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByTestId("suggestion-count")).toHaveTextContent("1 suggestion");  // collapsed is not dismissed
    await userEvent.click(header);
    expect(screen.getByText("Night Clubs")).toBeInTheDocument();
  });

  it("an unknown theme falls back to Other instead of vanishing", () => {
    setup([makeBubble("b_q", "Mystery", { theme: "not-a-theme" })]);
    expect(within(screen.getByRole("region", { name: "Other" })).getByText("Mystery")).toBeInTheDocument();
  });

  it("Keep, Restore and Drop call back with the right action (Drop on every status)", async () => {
    const onAction = setup();
    await userEvent.click(screen.getByRole("button", { name: "Keep Night Clubs" }));
    expect(onAction).toHaveBeenLastCalledWith("b_s", "keep");
    await userEvent.click(screen.getByRole("button", { name: "Restore Avoid Tourist Traps" }));
    expect(onAction).toHaveBeenLastCalledWith("b_x", "restore");
    for (const [name, id] of [["Night Markets", "b_a"], ["Night Clubs", "b_s"], ["Avoid Tourist Traps", "b_x"]]) {
      await userEvent.click(screen.getByRole("button", { name: `Drop ${name}` }));
      expect(onAction).toHaveBeenLastCalledWith(id, "drop");
    }
  });

  it("shows merged aliases as a tooltip and an empty state", () => {
    setup([makeBubble("b_a", "Night Markets", { theme: "nightlife", aliases: ["Evening Street Markets"] })]);
    expect(screen.getByText("Night Markets").closest("span[title]")).toHaveAttribute("title", "Also known as: Evening Street Markets");
    render(<BubblePills bubbles={[]} themes={THEMES} styles={{}} isNew={() => false} onAction={() => {}} />);
    expect(screen.getByText(/No interests in this trip yet/)).toBeInTheDocument();
  });
});

describe("BubblePills: interest info", () => {
  it("has an info button on every pill only when asked for, and reports which bubble", async () => {
    const onInfo = vi.fn();
    const bubbles = [makeBubble("b_a", "Night Markets", { theme: "nightlife" }), makeBubble("b_x", "Avoid Tourist Traps", { theme: "other", status: "avoided" })];
    const { unmount } = render(<BubblePills bubbles={bubbles} themes={THEMES} styles={styles} isNew={() => false} onAction={() => {}} />);
    expect(screen.queryByRole("button", { name: /^About / })).not.toBeInTheDocument();
    unmount();
    render(<BubblePills bubbles={bubbles} themes={THEMES} styles={styles} isNew={() => false} onAction={() => {}} onInfo={onInfo} />);
    await userEvent.click(screen.getByRole("button", { name: "About Night Markets" }));
    expect(onInfo).toHaveBeenLastCalledWith("b_a");
    await userEvent.click(screen.getByRole("button", { name: "About Avoid Tourist Traps" }));
    expect(onInfo).toHaveBeenLastCalledWith("b_x");
  });
});
