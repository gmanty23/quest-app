import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeStamp } from "@/test/fixtures";
import { Stamp } from "./Stamp";

const styles = { b_night_markets: { icon: "moon", color: "#4c3a8a" } };

describe("Stamp", () => {
  it("draws the quest motto and QUEST COMPLETED on the seal", () => {
    render(<Stamp stamp={makeStamp(1, { badge_motto: "Followed the lantern glow" })} styles={styles} />);
    expect(screen.getByRole("img", { name: "Quest 1 stamp" })).toBeInTheDocument();
    expect(screen.getByText("QUEST COMPLETED")).toBeInTheDocument();
    expect(screen.getByText("FOLLOWED THE LANTERN GLOW")).toBeInTheDocument();
  });

  it("falls back to the title when there is no motto, and to a default style for an unknown bubble", () => {
    render(<Stamp stamp={makeStamp(2, { badge_motto: "", primary_bubble_id: "b_gone" })} styles={styles} />);
    expect(screen.getByText("QUEST 2")).toBeInTheDocument();
  });

  it("gives every seal its own text paths (unique ids)", () => {
    const { container } = render(<><Stamp stamp={makeStamp(1)} styles={styles} /><Stamp stamp={makeStamp(2)} styles={styles} /></>);
    const ids = [...container.querySelectorAll("path[id]")].map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
