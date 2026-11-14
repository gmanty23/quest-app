import { describe, expect, it } from "vitest";
import { Camera, Clapperboard, Compass, Coffee, IceCreamCone, Landmark, Palette, ShoppingBag, Trophy, Utensils, Wine } from "lucide-react";
import { questIcon } from "./quest-icon";

describe("questIcon", () => {
  it("shows a plate for food missions", () => {
    expect(questIcon(["🌧️ Rain Safe", "🍲 Foodie"])).toBe(Utensils);
  });
  it("shows a landmark for architecture and history missions", () => {
    expect(questIcon(["🌧️ Rain Safe", "🏛️ Architecture"])).toBe(Landmark);
    expect(questIcon(["🌧️ Rain Safe", "⛏️ Archaeology"])).toBe(Landmark);
  });
  it("shows a glass for the wine mission", () => {
    expect(questIcon(["🍷 Must-Try", "🕰️ History"])).toBe(Wine);
  });
  it("shows a gelato cone for sweet tooth", () => {
    expect(questIcon(["🍨 Sweet Tooth", "🚫 Avoid Tourist Traps"])).toBe(IceCreamCone);
  });
  it("shows a coffee cup for the cafe mission", () => {
    expect(questIcon(["🌧️ Rain Safe", "☕ Leisure"])).toBe(Coffee);
  });
  it("shows a palette for art and a bag for leather goods", () => {
    expect(questIcon(["🖼️ Art Buff", "🧘 Relaxed Pace"])).toBe(Palette);
    expect(questIcon(["🛍️ Local Goods", "🧵 Artisan"])).toBe(ShoppingBag);
  });
  it("shows a camera for photo hunts and a trophy for football", () => {
    expect(questIcon(["📸 Tourist Classic", "🍀 Superstition"])).toBe(Camera);
    expect(questIcon(["⚽ Sports", "🗣️ Social"])).toBe(Trophy);
  });
  it("shows a clapperboard for pop culture missions", () => {
    expect(questIcon(["🎮 Pop Culture", "🏛️ Architecture"])).toBe(Clapperboard);
  });
  it("defaults to a compass for unknown tags", () => {
    expect(questIcon(["🧘 Slow Morning"])).toBe(Compass);
  });
});
