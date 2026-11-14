import { describe, expect, it } from "vitest";
import { Compass } from "lucide-react";
import { ICON_COMPONENTS, iconFor, styleFor } from "./icons";

// Must equal backend/app/badges.py ICONS (the backend test checks every rule's icon is in that list).
const BACKEND_ICONS = ["moon", "utensils", "store", "landmark", "coffee", "footprints", "palette", "mountain", "binoculars", "bath", "shopping-bag", "paw-print", "book-open", "history", "compass"];

describe("icon lookup", () => {
  it("has a component for every icon name the backend can send", () => {
    expect(Object.keys(ICON_COMPONENTS).sort()).toEqual([...BACKEND_ICONS].sort());
  });
  it("falls back to the compass for unknown names", () => {
    expect(iconFor("nope")).toBe(Compass);
    expect(iconFor(undefined)).toBe(Compass);
  });
  it("styleFor falls back to the default style for unknown bubbles", () => {
    expect(styleFor({ b_a: { icon: "moon", color: "#000" } }, "b_a").icon).toBe("moon");
    expect(styleFor({}, "b_x").icon).toBe("compass");
    expect(styleFor(undefined, null).icon).toBe("compass");
  });
});
