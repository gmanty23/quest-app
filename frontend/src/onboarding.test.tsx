import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { groupByRegion } from "./lib/format";
import { makeState, makeTrip } from "./test/fixtures";
import { makeTestClient } from "./test/utils";

vi.mock("@/lib/api", () => ({
  api: { getState: vi.fn(), getBoard: vi.fn(), settings: vi.fn(), dnaText: vi.fn(), trip: vi.fn(), searchCities: vi.fn(), addCity: vi.fn() },
  ApiError: class extends Error {}, API_URL: "",
}));
vi.mock("@/components/quests/QuestMap", () => ({ QuestMap: () => <div data-testid="quest-map" /> }));
import { api } from "@/lib/api";
const A = vi.mocked(api);

const fresh = () => makeState({ needs_destination: true, needs_interests: true, trip: makeTrip({ bubbles: {} }) });
const chosen = (city: string) => makeState({ needs_destination: false, needs_interests: true, trip: makeTrip({ city, bubbles: {} }) });

describe("first run: destination -> interests -> quests", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    A.getBoard.mockResolvedValue({ board: [], board_accepted: [], meta: {}, generated: true, pregenerated: false });
  });

  it("asks where you are travelling, grouped by region, and saves the city", async () => {
    A.getState.mockResolvedValue(fresh());
    A.settings.mockResolvedValue(chosen("tokyo"));
    render(<App client={makeTestClient()} />);
    expect(await screen.findByRole("heading", { name: "Where are you travelling?" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Quests" })).toBeNull();  // nothing else before a destination
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Taiwan", "Japan", "Any other city"]);
    await userEvent.click(within(screen.getByRole("region", { name: "Japan" })).getByRole("button", { name: /Tokyo/ }));
    expect(A.settings).toHaveBeenCalledWith({ city: "tokyo" });
    expect(await screen.findByRole("heading", { name: "What are you into?" })).toBeInTheDocument();
    expect(screen.getByText(/Trip to Tokyo/)).toBeInTheDocument();
  });

  it("finds any other city: the traveller picks the right namesake and goes there", async () => {
    const es = { name: "Valencia", state: "Valencian Community", country: "Spain", countrycode: "es", lat: 39.5, lng: -0.4, extent: null, osm_id: 1 };
    A.getState.mockResolvedValue(fresh());
    A.searchCities.mockResolvedValue([es, { ...es, state: "Carabobo", country: "Venezuela", countrycode: "ve", osm_id: 2 }]);
    A.addCity.mockResolvedValue({ key: "valencia_es_1", label: "Valencia", country: "Spain", region: "Your cities", custom: true });
    A.settings.mockResolvedValue(chosen("valencia_es_1"));
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText("Search any city"), "valencia{Enter}");
    expect(await screen.findByRole("button", { name: /Carabobo, Venezuela/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Valencian Community, Spain/ }));
    expect(await screen.findByRole("heading", { name: "What are you into?" })).toBeInTheDocument();
    expect(A.addCity.mock.calls[0][0]).toEqual(es);
    expect(A.settings).toHaveBeenCalledWith({ city: "valencia_es_1" });
  });

  it("says when no city has that name, and when the map does not answer", async () => {
    A.getState.mockResolvedValue(fresh());
    A.searchCities.mockResolvedValueOnce([]).mockRejectedValueOnce(new Error("The map search did not answer."));
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText("Search any city"), "xyzzy{Enter}");
    expect(await screen.findByText(/No city with that name/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("did not answer");
  });

  it("asks for interests once, then opens the Quests tab", async () => {
    A.getState.mockResolvedValue(chosen("tokyo"));
    const done = makeState({ trip: makeTrip({ city: "tokyo" }) });
    A.dnaText.mockResolvedValue({ state: done, added: ["Temples"], merged: [], avoided: [] });
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText(/Tell your AI guide/), "temples, night markets");
    await userEvent.click(screen.getByRole("button", { name: /Start exploring/ }));
    expect(A.dnaText).toHaveBeenCalledWith("temples, night markets");
    expect(await screen.findByRole("tab", { name: "Quests" })).toHaveAttribute("aria-selected", "true");
  });

  it("says so when the text had no interest in it, and stays on the step", async () => {
    A.getState.mockResolvedValue(chosen("tokyo"));
    A.dnaText.mockResolvedValue({ state: chosen("tokyo"), added: [], merged: [], avoided: [] });
    render(<App client={makeTestClient()} />);
    await userEvent.type(await screen.findByLabelText(/Tell your AI guide/), "hmm");
    await userEvent.click(screen.getByRole("button", { name: /Start exploring/ }));
    expect(await screen.findByText("Nothing new found in that text.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "What are you into?" })).toBeInTheDocument();
  });

  it("'change' goes back to the city picker", async () => {
    A.getState.mockResolvedValue(chosen("tokyo"));
    A.settings.mockResolvedValue(chosen("taipei"));
    render(<App client={makeTestClient()} />);
    await userEvent.click(await screen.findByRole("button", { name: "change" }));
    await userEvent.click(screen.getByRole("button", { name: /Taipei/ }));
    expect(A.settings).toHaveBeenCalledWith({ city: "taipei" });
    expect(await screen.findByText(/Trip to Taipei/)).toBeInTheDocument();
  });

  it("an existing traveller goes straight to the tabs; a new trip opens Quests (no interest question)", async () => {
    A.getState.mockResolvedValue(makeState());
    A.trip.mockResolvedValue(makeState({ trip: makeTrip({ trip_id: "trip_2", city: "tokyo" }) }));
    render(<App client={makeTestClient()} />);
    await userEvent.click(await screen.findByRole("tab", { name: "Trip DNA" }));
    await userEvent.click(await screen.findByRole("button", { name: /Create New Trip/ }));
    await userEvent.selectOptions(screen.getByLabelText(/City/), "tokyo");
    await userEvent.click(screen.getByRole("button", { name: "Create trip" }));
    expect(A.trip).toHaveBeenCalledWith({ name: "", city: "tokyo" });
    expect(await screen.findByRole("tab", { name: "Quests" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("heading", { name: "What are you into?" })).toBeNull();
  });
});

describe("groupByRegion", () => {
  it("orders Taiwan, Japan, then others; keeps the file order inside a group", () => {
    const d = (key: string, region: string) => ({ key, label: key, country: "", region, custom: false });
    expect(groupByRegion([d("a", "Europe"), d("b", "Mars"), d("c", "Taiwan"), d("e", "Japan"), d("f", "Taiwan"), d("g", "")])
      .map(([r, cs]) => [r, cs.map((c) => c.key)])).toEqual([
      ["Taiwan", ["c", "f"]], ["Japan", ["e"]], ["Europe", ["a"]], ["Mars", ["b"]], ["Other", ["g"]],
    ]);
  });
});
