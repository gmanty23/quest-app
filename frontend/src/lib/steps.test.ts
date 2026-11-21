import { Bath, Binoculars, Camera, Coffee, Drama, Flame, Footprints, MapPin, Mountain, Search, ShoppingBag, Sparkles, Ticket, Utensils, Wine } from "lucide-react";
import taipeiRaw from "../../../backend/tests/fixtures/mock_quests_taipei.json?raw";
import tokyoRaw from "../../../backend/tests/fixtures/mock_quests_tokyo.json?raw";
import { DEFAULT_STEP_ICON, stepIcon } from "./steps";

describe("stepIcon (decision #101)", () => {
  it.each([
    ["Take the classic photo of the main hall with Tokyo Tower", Camera],
    ["Try the milky white bath", Bath],
    ["Waft incense smoke over yourself at the big burner", Flame],
    ["Draw an omikuji fortune slip", Sparkles],
    ["Watch a rakugo storyteller kneeling on a cushion", Drama],
    ["Have one drink and talk with the bartender", Wine],
    ["Drink a bowl of matcha with a sweet", Coffee],  // tea before alcohol
    ["Order a coffee and the egg sandwich", Coffee],
    ["Try one seafood snack you have never had", Utensils],
    ["Buy one small kitchen tool to take home", ShoppingBag],
    ["Book a time slot for the rooftop deck", Ticket],
    ["Buy a ticket at the door; the programme runs continuously", Ticket],
    ["Climb them without stopping (hold the rail)", Mountain],
    ["Look up at the great central hall", Search],
    ["Stay until the city lights come on", Footprints],
    ["Find Mount Fuji from the deck", Binoculars],
    ["Sentō manners matter", Bath],  // accents do not matter
    ["Ponder quietly", MapPin],  // nothing matched: a neutral pin
  ])("%s", (step, icon) => {
    expect(stepIcon(step)).toBe(icon);
  });

  it("gives a specific icon to almost every step of both mission banks", () => {
    const steps = [taipeiRaw, tokyoRaw].flatMap((raw) =>
      (JSON.parse(raw) as { templates: { subquests: string[] }[] }).templates.flatMap((t) => t.subquests));
    const generic = steps.filter((s) => stepIcon(s) === DEFAULT_STEP_ICON);
    expect(steps.length).toBeGreaterThan(300);
    expect(generic.length / steps.length).toBeLessThan(0.1);
  });
});
