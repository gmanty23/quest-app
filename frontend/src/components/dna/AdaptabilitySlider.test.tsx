import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AdaptabilitySlider } from "./AdaptabilitySlider";

describe("How quickly should the app adapt to you? (DECISIONS #102)", () => {
  it("shows the current level and reports the chosen one as the setting value", async () => {
    const onChange = vi.fn();
    render(<AdaptabilitySlider value="balanced" onChange={onChange} />);
    expect(screen.getByRole("slider", { name: "How quickly should the app adapt to you?" })).toHaveAttribute("aria-valuetext", "Balanced");
    await userEvent.click(screen.getByRole("button", { name: "Quick" }));
    expect(onChange).toHaveBeenCalledWith("flexible");
    await userEvent.click(screen.getByRole("button", { name: "Steady" }));
    expect(onChange).toHaveBeenLastCalledWith("rigid");
  });
});
