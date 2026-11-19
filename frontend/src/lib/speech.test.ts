import { describe, expect, it } from "vitest";
import { joinSpoken } from "./speech";

describe("joinSpoken", () => {
  it("appends speech to what was typed with one space", () => {
    expect(joinSpoken("I like tea.  ", " night markets ")).toBe("I like tea. night markets");
    expect(joinSpoken("", "temples")).toBe("temples");
    expect(joinSpoken("keep this", "   ")).toBe("keep this");
  });
});
