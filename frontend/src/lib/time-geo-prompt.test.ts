import { describe, expect, it } from "vitest";
import { doneIn, estimateLabel, formatElapsed, minutesLabel } from "./format";
import { filterLandmarks, haversine, nearestLandmarks } from "./geo";
import { DEFAULT_PROMPT, splitPrompt } from "./photoPrompt";

const LMS = [
  { name: "Taipei 101", lat: 25.0339, lng: 121.5645, neighborhood: "Xinyi" },
  { name: "Longshan Temple", lat: 25.0372, lng: 121.4999, neighborhood: "Wanhua" },
  { name: "Café Ōmori", lat: 25.05, lng: 121.52, neighborhood: "" },
];

describe("time labels", () => {
  it("formats estimates, timers and time taken", () => {
    expect(minutesLabel(45)).toBe("45 min");
    expect(minutesLabel(65)).toBe("1 h 05");
    expect(estimateLabel(45, 60)).toBe("≈ 45–60 min");
    expect(estimateLabel(50, 65)).toBe("≈ 50 min–1 h 05");
    expect(estimateLabel(null, null)).toBeNull();
    expect(formatElapsed(3_725_000)).toBe("1:02:05");
    expect(formatElapsed(-5)).toBe("0:00:00");
    expect(doneIn("2026-11-23T10:00:00Z", "2026-11-23T10:40:00Z")).toBe("Done in 40 min");
    expect(doneIn("", "2026-11-23T10:40:00Z")).toBeNull();
  });
});

describe("geo", () => {
  it("sorts landmarks by distance and filters them by typed words", () => {
    expect(haversine(25, 121, 25, 121)).toBe(0);
    expect(haversine(25.0339, 121.5645, 25.0372, 121.4999)).toBeCloseTo(6.5, 0);
    expect(nearestLandmarks(25.037, 121.5, LMS, 2).map((l) => l.name)).toEqual(["Longshan Temple", "Café Ōmori"]);
    expect(filterLandmarks("cafe omo", LMS).map((l) => l.name)).toEqual(["Café Ōmori"]);
    expect(filterLandmarks("xinyi", LMS).map((l) => l.name)).toEqual(["Taipei 101"]);
    expect(filterLandmarks("  ", LMS)).toEqual([]);
  });
});

describe("splitPrompt", () => {
  it("splits the scene from the selfie cue", () => {
    expect(splitPrompt("The smoke curling up, then your face mid-wish!")).toEqual({ scene: "The smoke curling up", selfie: "your face mid-wish" });
    expect(splitPrompt("Your cup from above")).toEqual({ scene: "Your cup from above", selfie: "your reaction" });
    expect(splitPrompt(undefined).scene).toBe(DEFAULT_PROMPT.split(", then")[0]);
  });
});
