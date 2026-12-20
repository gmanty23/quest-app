import { describe, expect, it } from "vitest";
import { cityLabel, rememberCities } from "./format";
import { isEnglish, languageName } from "./speak";

describe("cities and languages of any city", () => {
  it("shows a city's name, never its key", () => {
    rememberCities([{ key: "valencia_es_1", label: "Valencia" }]);
    rememberCities(undefined);
    expect(cityLabel("valencia_es_1")).toBe("Valencia");
    expect(cityLabel("taipei")).toBe("Taipei");
  });
  it("names a phrase's language in its own words, and needs no help in English", () => {
    expect(languageName("es")).toBe("Español");
    expect(languageName("not a tag")).toBe("Local");
    expect(isEnglish("en-GB")).toBe(true);
    expect(isEnglish("es")).toBe(false);
    expect(isEnglish(null)).toBe(false);
  });
});
