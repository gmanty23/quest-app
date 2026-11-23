import { describe, expect, it } from "vitest";
import { groupByQuest } from "./gallery";
import { makeProof } from "@/test/fixtures";
import { cameraSupported, fitSize } from "./camera";

describe("camera helpers", () => {
  it("fitSize keeps the ratio, caps the longer side and never upscales", () => {
    expect(fitSize(4032, 3024)).toEqual({ w: 1280, h: 960 });
    expect(fitSize(1080, 1920)).toEqual({ w: 720, h: 1280 });
    expect(fitSize(640, 480)).toEqual({ w: 640, h: 480 });
    expect(fitSize(0, 480)).toEqual({ w: 0, h: 0 });
  });

  it("jsdom has no camera: the capture sheet uses the file fallback", () => {
    expect(cameraSupported()).toBe(false);
  });
});

describe("groupByQuest", () => {
  it("orders missions by their first photo and steps by mission order", () => {
    const g = groupByQuest([makeProof(2, 2), makeProof(1, 0), makeProof(2, 0)]);
    expect(g.map((x) => [x.quest_id, x.proofs.map((p) => p.step)])).toEqual([["q2", [0, 2]], ["q1", [0]]]);
  });
});
