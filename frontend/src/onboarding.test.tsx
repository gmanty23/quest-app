import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { groupByRegion } from "./lib/format";
import { makeState, makeTrip } from "./test/fixtures";
import { makeTestClient } from "./test/utils";

vi.mock("@/lib/api", () => ({
  api: { getState: vi.fn(), getBoard: vi.fn(), settings: vi.fn(), dnaText: vi.fn(), trip: vi.fn() },
  ApiError: class extends Error {}, API_URL: "",
}));
vi.mock("@/components/quests/QuestMap", () => ({ QuestMap: () => <div data-testid="quest-map" /> }));
import { api } from "@/lib/api";
const A = vi.mocked(api);

const fresh = () => makeState({ needs_destination: true, needs_interests: true, trip: makeTrip({ bubbles: {} }) });
const chosen = (city: string) => makeState({ needs_destination: false, needs_interests: true, trip: makeTrip({ city, bubbles: {} }) });

describe("first run: destination -> interests -> quests (decision #97)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    A.getBoard.mockResolvedValue({ board: [], board_accepted: [], meta: {}, generated: true, pregenerated: false });
  });

  it("asks where you are travelling, grouped by region, and saves the city", async () => {
    A.getState.mockResolvedValue(fresh());
    A.settings.mockResolvedValue(chosen("tainan"));
    render(<App client={makeTestClient()} />);
    expect(await screen.findByRole("heading", { name: "Where are you travelling?" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Quests" })).toBeNull();  // nothing else before a destination
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Taiwan", "East Asia", "Europe"]);
    await userEvent.click(within(screen.getByRole("region", { name: "Taiwan" })).getByRole("button", { name: /Tainan/ }));
    expect(A.settings).toHaveBeenCalledWith({ city: "tainan" });
    expect(await screen.findByRole("heading", { name: "What are you into?" })).toBeInTheDocument();
    expect(screen.getByText(/Trip to Tainan/)).toBeInTheDocument();
  });

  it("asks for interests once, then opens the Quests tab", async () => {
    A.getState.mockResolvedValue(chosen("tainan"));
    const done = makeState({ trip: makeTrip({ city: "tainan" }) });
    A.dnaText.mockResolvedValue({ state: done, added: ["Temples"], merged: [], avoided: [] });
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText(/Tell your AI guide/), "temples, night markets");
    await userEvent.click(screen.getByRole("button", { name: /Start exploring/ }));
    expect(A.dnaText).toHaveBeenCalledWith("temples, night markets");
    expect(await screen.findByRole("tab", { name: "Quests" })).toHaveAttribute("aria-selected", "true");
  });

  it("says so when the text had no interest in it, and stays on the step", async () => {
    A.getState.mockResolvedValue(chosen("kyoto"));
    A.dnaText.mockResolvedValue({ state: chosen("kyoto"), added: [], merged: [], avoided: [] });
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText(/Tell your AI guide/), "hmm");
    await userEvent.click(screen.getByRole("button", { name: /Start exploring/ }));
    expect(await screen.findByText("Nothing new found in that text.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "What are you into?" })).toBeInTheDocument();
  });

  it("'change' goes back to the city picker", async () => {
    A.getState.mockResolvedValue(chosen("tainan"));
    A.settings.mockResolvedValue(chosen("kyoto"));
    render(<App client={makeTestClient()} />);
    await userEvent.click(await screen.findByRole("button", { name: "change" }));
    await userEvent.click(screen.getByRole("button", { name: /Kyoto/ }));
    expect(A.settings).toHaveBeenCalledWith({ city: "kyoto" });
    expect(await screen.findByText(/Trip to Kyoto/)).toBeInTheDocument();
  });

  it("an existing traveller goes straight to the tabs; a new trip opens Quests (no interest question)", async () => {
    A.getState.mockResolvedValue(makeState());
    A.trip.mockResolvedValue(makeState({ trip: makeTrip({ trip_id: "trip_2", city: "florence" }) }));
    render(<App client={makeTestClient()} />);
    await userEvent.click(await screen.findByRole("tab", { name: "Trip DNA" }));
    await userEvent.click(await screen.findByRole("button", { name: /Create New Trip/ }));
    await userEvent.selectOptions(screen.getByLabelText(/City/), "florence");
    await userEvent.click(screen.getByRole("button", { name: "Create trip" }));
    expect(A.trip).toHaveBeenCalledWith({ name: "", city: "florence" });
    expect(await screen.findByRole("tab", { name: "Quests" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("heading", { name: "What are you into?" })).toBeNull();
  });
});

describe("groupByRegion", () => {
  it("orders Taiwan, East Asia, Europe, then others; keeps the file order inside a group", () => {
    const d = (key: string, region: string) => ({ key, label: key, country: "", region });
    expect(groupByRegion([d("a", "Europe"), d("b", "Mars"), d("c", "Taiwan"), d("e", "East Asia"), d("f", "Taiwan"), d("g", "")])
      .map(([r, cs]) => [r, cs.map((c) => c.key)])).toEqual([
      ["Taiwan", ["c", "f"]], ["East Asia", ["e"]], ["Europe", ["a"]], ["Mars", ["b"]], ["Other", ["g"]],
    ]);
  });
});
