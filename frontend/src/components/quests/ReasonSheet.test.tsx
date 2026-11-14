import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ReasonSheet } from "./ReasonSheet";

const library = [
  { text: "vegetarian only", kind: "soft" as const, uses: 3, last_used: "" },
  { text: "with a stroller", kind: "soft" as const, uses: 1, last_used: "" },
];

function setup(mode: "decline" | "abandon" = "decline") {
  const onSubmit = vi.fn();
  render(<ReasonSheet open mode={mode} library={library} onSubmit={onSubmit} onOpenChange={() => {}} />);
  return onSubmit;
}

describe("ReasonSheet", () => {
  it.each([
    ["Too expensive", "too_expensive"], ["Too far", "too_far"], ["Not interested", "not_interested"],
    ["Raining", "raining"], ["Too tired", "tired"], ["Too social for today", "battery"],
  ])("chip %s sends reason %s", async (label, reason) => {
    const onSubmit = setup();
    await userEvent.click(screen.getByRole("button", { name: label }));
    expect(onSubmit).toHaveBeenCalledWith({ reason });
  });

  it("accepts any free text as a custom reason (constraints are open-ended)", async () => {
    const onSubmit = setup();
    await userEvent.click(screen.getByRole("button", { name: /Add custom reason/ }));
    await userEvent.type(screen.getByLabelText("Custom reason"), "my feet hurt");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(onSubmit).toHaveBeenCalledWith({ reason: "custom", custom_text: "my feet hurt" });
  });

  it("does not send an empty custom reason", async () => {
    setup();
    await userEvent.click(screen.getByRole("button", { name: /Add custom reason/ }));
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("offers frequent constraints (most used first) as one-tap reasons", async () => {
    const onSubmit = setup();
    const chips = screen.getAllByRole("button").map((b) => b.textContent);
    expect(chips.indexOf("vegetarian only")).toBeLessThan(chips.indexOf("with a stroller"));
    await userEvent.click(screen.getByRole("button", { name: "vegetarian only" }));
    expect(onSubmit).toHaveBeenCalledWith({ reason: "custom", custom_text: "vegetarian only" });
  });

  it("abandon mode: different title and a way to skip the reason", async () => {
    const onSubmit = setup("abandon");
    expect(screen.getByRole("heading", { name: "Why abandon this quest?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Abandon without a reason" }));
    expect(onSubmit).toHaveBeenCalledWith({});
  });

  it("decline mode has no skip button", () => {
    setup("decline");
    expect(screen.getByRole("heading", { name: "Why pass on this?" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /without a reason/ })).not.toBeInTheDocument();
  });
});
