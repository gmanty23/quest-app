import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";

describe("App shell", () => {
  it("renders the three tabs and starts on Quests", () => {
    render(<App />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Quests", "Passport", "Trip DNA"]);
    expect(screen.getByRole("heading", { name: "Field Guide" })).toBeInTheDocument();
  });

  it("switches tabs", async () => {
    render(<App />);
    await userEvent.click(screen.getByRole("tab", { name: "Passport" }));
    expect(screen.getByRole("heading", { name: "Active Journal" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Trip DNA" }));
    expect(screen.getByRole("heading", { name: "Traveler Profile" })).toBeInTheDocument();
  });
});
