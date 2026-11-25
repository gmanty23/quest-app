import { describe, expect, it } from "vitest";
import { makeStamp, makeState } from "@/test/fixtures";
import { isBeingDrawn, stampsBeingDrawn } from "./queries";

describe("stampsBeingDrawn (poll faster while the AI stamp picture is drawn, DECISIONS #126, #131)", () => {
  const now = Date.parse("2026-11-23T12:00:00Z");
  const done = (secAgo: number) => new Date(now - secAgo * 1000).toISOString();
  it("is true only for a fresh stamp still missing its Full AI picture", () => {
    const s = makeState({ stamp_art_modes: ["full"] });
    s.profile.stamps = [makeStamp(1, { completed_at: done(10), art: { hybrid: "h.png" } })]; // an old hybrid does not count
    expect(stampsBeingDrawn(s, now)).toBe(true);
    s.profile.stamps[0].art = { full: "f.png" };
    expect(stampsBeingDrawn(s, now)).toBe(false);
    s.profile.stamps = [makeStamp(2, { completed_at: done(600) })];
    expect(stampsBeingDrawn(s, now)).toBe(false); // old stamp: stop polling
    expect(stampsBeingDrawn(makeState({ stamp_art_modes: [] }), now)).toBe(false);
    expect(isBeingDrawn(makeStamp(3, { completed_at: done(5) }), [], now)).toBe(false); // switched off
  });
});
