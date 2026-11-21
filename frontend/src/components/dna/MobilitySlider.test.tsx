import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { whyThisQuest } from "@/lib/explain";
import { makeCard, makeTrip } from "@/test/fixtures";
import { ConstraintBar } from "../quests/ConstraintBar";
import { ReplanSheet } from "../quests/ReplanSheet";
import { MobilitySlider } from "./MobilitySlider";

describe("How far will you go? (DECISIONS #82, #103)", () => {
  it("offers four plain levels and reports the chosen one", async () => {
    const onChange = vi.fn();
    render(<MobilitySlider value="city" hasAnchor onChange={onChange} />);
    expect(screen.getByRole("slider", { name: "How far will you go?" })).toHaveAttribute("aria-valuetext", "Anywhere in the city");
    await userEvent.click(screen.getByRole("button", { name: "My neighbourhood" }));
    expect(onChange).toHaveBeenCalledWith("neighbourhood");
    for (const l of ["Nearby areas", "Anywhere in the city", "Day trip"]) expect(screen.getByRole("button", { name: l })).toBeInTheDocument();
  });

  it("asks for 'I'm near…' when a close range cannot be checked yet", () => {
    render(<MobilitySlider value="nearby" hasAnchor={false} onChange={() => {}} />);
    expect(screen.getByTestId("mobility-hint")).toHaveTextContent("Set “I'm near…”");
  });

  it("can be changed from the Replan sheet", async () => {
    const onMobility = vi.fn();
    render(<ReplanSheet open trip={makeTrip()} library={[]} onToggle={() => {}} onMobility={onMobility} onApply={() => {}} onOpenChange={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Day trip" }));
    expect(onMobility).toHaveBeenCalledWith("region");
  });

  it("shows a non-default range next to the anchor", () => {
    render(<ConstraintBar trip={makeTrip({ mobility: "neighbourhood" })} onRemove={() => {}} onAnchor={() => {}} />);
    expect(screen.getByTestId("mobility-chip")).toHaveTextContent("My neighbourhood");
  });

  it("'Why this quest?' names the range the distance was checked against", () => {
    const card = makeCard(1);
    card.candidate.distance_km = 1.2;
    const trip = makeTrip({ mobility: "neighbourhood", anchor: { lat: 25, lng: 121, label: "Taipei 101" } });
    const why = whyThisQuest(card, trip, {}, undefined, "passthrough");
    expect(why.checks.map((c) => c.text)).toContain("1.2 km from Taipei 101, within your “My neighbourhood” range");
  });
});
