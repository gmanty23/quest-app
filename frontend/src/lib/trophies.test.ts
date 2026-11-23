import { describe, expect, it } from "vitest";
import { makeTrophy } from "@/test/fixtures";
import { voiceLang } from "./speak";
import { earnedSince, newlyEarned, progress, shelves, trophyToast, unitLabel } from "./trophies";

describe("trophies", () => {
  it("progress, shelves and new tiers", () => {
    const a = makeTrophy("missions", 3), b = makeTrophy("stars", 0), g = makeTrophy("photos", 20, { tiers: [1, 5, 20] });
    expect(progress(a)).toBeCloseTo(0.6);
    expect(progress(g)).toBe(1);
    const { inProgress, earned } = shelves([b, a, g]);
    expect(inProgress.map((t) => t.id)).toEqual(["missions", "stars"]);
    expect(earned.map((t) => t.id)).toEqual(["photos", "missions"]);
    expect(newlyEarned(undefined, [a])).toEqual([]); // first load: silent
    expect(newlyEarned([makeTrophy("missions", 4, { name: "Quest Hunter" })], [makeTrophy("missions", 5, { name: "Quest Hunter" })])).toEqual(["Quest Hunter · Silver"]);
    expect(earnedSince([a], "2026-11-20T12:00:00Z")).toEqual([]); // bronze was on the 20th at 10:00
    expect(earnedSince([a], "2026-11-19T00:00:00Z")).toHaveLength(1);
  });

  it("labels: singular units and one combined toast", () => {
    expect(unitLabel("missions", 1)).toBe("mission");
    expect(unitLabel("days in a row", 1)).toBe("day in a row");
    expect(unitLabel("five-star missions", 1)).toBe("five-star mission");
    expect(unitLabel("photos", 2)).toBe("photos");
    expect(trophyToast([])).toBeNull();
    expect(trophyToast(["A · Bronze"])).toBe("🏆 New trophy: A · Bronze");
    expect(trophyToast(["A · Bronze", "B · Bronze"])).toBe("🏆 2 new trophies: A · Bronze, B · Bronze");
  });

  it("maps the city's language to a browser voice", () => {
    expect(voiceLang("zh-Hant")).toBe("zh-TW");
    expect(voiceLang("ja")).toBe("ja-JP");
    expect(voiceLang(null)).toBe("zh-TW");
  });
});
