import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { makeState } from "./test/fixtures";
import { render } from "@testing-library/react";
import { makeTestClient } from "./test/utils";

vi.mock("@/lib/api", () => ({ api: { getState: vi.fn(), getBoard: vi.fn() }, ApiError: class extends Error {}, API_URL: "" }));
vi.mock("@/components/quests/QuestMap", () => ({ QuestMap: () => <div data-testid="quest-map" /> }));
import { api } from "@/lib/api";

describe("App shell", () => {
  beforeEach(() => {
    vi.mocked(api.getState).mockResolvedValue(makeState());
  });

  it("renders the three tabs and starts on Quests", async () => {
    render(<App client={makeTestClient()} />);
    expect(screen.getAllByRole("tab", { name: /^(Quests|Passport|Trip DNA)$/ }).map((t) => t.textContent)).toEqual(["Quests", "Passport", "Trip DNA"]);
    expect(await screen.findByRole("heading", { name: "Taipei Field Guide" })).toBeInTheDocument();
  });

  it("switches tabs", async () => {
    render(<App client={makeTestClient()} />);
    await userEvent.click(screen.getByRole("tab", { name: "Passport" }));
    expect(await screen.findByRole("heading", { name: "Active Journal: Taipei" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Trip DNA" }));
    expect(await screen.findByRole("heading", { name: "Traveler Profile" })).toBeInTheDocument();
  });

  it("shows a readable error when the backend is down", async () => {
    vi.mocked(api.getState).mockRejectedValue(new Error("Can't reach the server. Is the backend running on port 8000?"));
    render(<App client={makeTestClient()} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the server");
  });
});
