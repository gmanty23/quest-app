import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeState } from "@/test/fixtures";
import { TripList } from "./TripList";

function setup() {
  const state = makeState();
  state.trips.push({ trip_id: "trip_2", name: "Tokyo weekend", city: "tokyo", created_at: "", n_bubbles: 3, n_stamps: 1,
    archetype_title: "Renaissance Wanderer", bubble_names: ["Renaissance Architecture", "Gelato", "Piazzas"], proofs: [] });
  state.trips.push({ trip_id: "trip_3", name: "Empty one", city: "taipei", created_at: "", n_bubbles: 0, n_stamps: 0, archetype_title: null, bubble_names: [], proofs: [] });
  const onSwitch = vi.fn(), onCreate = vi.fn();
  render(<TripList state={state} onSwitch={onSwitch} onCreate={onCreate} />);
  return { onSwitch, onCreate };
}

describe("TripList: each trip's final DNA is a memory you can revisit", () => {
  it("lists the other trips with their saved archetype", () => {
    setup();
    expect(screen.getByRole("button", { name: "Load Tokyo weekend" })).toHaveTextContent("Renaissance Wanderer");
    expect(screen.queryByRole("button", { name: "Load Taipei" })).not.toBeInTheDocument();  // the current trip is not a "past" trip
  });

  it("expands to show what the trip's interests were, read-only", async () => {
    setup();
    expect(screen.queryByText("Renaissance Architecture")).not.toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: /What this trip's DNA was/ })[0]);
    const list = screen.getByRole("list", { name: "Interests of Tokyo weekend" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Renaissance Architecture", "Gelato", "Piazzas"]);
    await userEvent.click(screen.getAllByRole("button", { name: /What this trip's DNA was/ })[0]);
    expect(screen.queryByText("Renaissance Architecture")).not.toBeInTheDocument();
  });

  it("says so when nothing was saved, and Load switches without touching the memory", async () => {
    const { onSwitch } = setup();
    await userEvent.click(screen.getAllByRole("button", { name: /What this trip's DNA was/ })[1]);
    expect(screen.getByText(/No interests were saved/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load Tokyo weekend" }));
    expect(onSwitch).toHaveBeenCalledWith("trip_2");
  });
});
