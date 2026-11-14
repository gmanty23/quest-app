import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeTrip } from "@/test/fixtures";
import { ReplanSheet } from "./ReplanSheet";

function setup(constraints: { text: string; kind: "raining" | "soft" }[] = []) {
  const onToggle = vi.fn(), onApply = vi.fn();
  render(<ReplanSheet open trip={makeTrip({ session_constraints: constraints })} onToggle={onToggle} onApply={onApply} onOpenChange={() => {}}
    library={[{ text: "vegetarian only", kind: "soft", uses: 2, last_used: "" }]} />);
  return { onToggle, onApply };
}

describe("ReplanSheet", () => {
  it("chips are toggles and show which constraints are on", async () => {
    const { onToggle } = setup([{ text: "Raining", kind: "raining" }]);
    expect(screen.getByRole("button", { name: "Raining" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Tired" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(screen.getByRole("button", { name: "Raining" }));
    expect(onToggle).toHaveBeenLastCalledWith("Raining", false);
    await userEvent.click(screen.getByRole("button", { name: "Tired" }));
    expect(onToggle).toHaveBeenLastCalledWith("Tired", true);
  });

  it("offers frequent constraints and accepts new free text", async () => {
    const { onToggle } = setup();
    await userEvent.click(screen.getByRole("button", { name: "vegetarian only" }));
    expect(onToggle).toHaveBeenLastCalledWith("vegetarian only", true);
    await userEvent.click(screen.getByRole("button", { name: /Add another reason/ }));
    await userEvent.type(screen.getByLabelText("Custom situation"), "with a stroller");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(onToggle).toHaveBeenLastCalledWith("with a stroller", true);
  });

  it("applies the new constraints", async () => {
    const { onApply } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Replan with these" }));
    expect(onApply).toHaveBeenCalled();
  });
});
