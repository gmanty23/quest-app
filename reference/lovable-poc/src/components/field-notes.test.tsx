import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FieldNotes } from "./field-notes";
import { QUESTS } from "@/lib/quest-state";
import { fieldNotesForQuest, prependGuideNote } from "@/lib/field-notes";

afterEach(() => { cleanup(); vi.useRealTimers(); });

function openNotes(id: string) {
  const quest = QUESTS.find((entry) => entry.id === id);
  if (!quest) throw new Error("Missing quest fixture");
  render(<FieldNotes quest={quest} />);
  fireEvent.click(screen.getByRole("button", { name: "Field Notes" }));
}

describe("field guide rules", () => {
  it("selects Assassin lore and hint categories independently of Plague notes", () => {
    expect(fieldNotesForQuest("q1").map((note) => [note.id, note.type])).toEqual([["pazzi", "Lore"], ["leap", "Hint"], ["medici", "Lore"], ["skyline", "Hint"], ["corridor", "Lore"], ["san-lorenzo", "Hint"]]);
  });
  it("selects Plague lore and survival categories", () => {
    expect(fieldNotesForQuest("q3").map((note) => [note.id, note.type])).toEqual([["contagion", "Lore"], ["ordering", "Survival"]]);
  });
  it("includes graffiti lore, a clue, and directions", () => {
    expect(fieldNotesForQuest("q2").map((note) => note.type)).toEqual(["Lore", "Hint", "Survival"]);
  });
  it("includes student cash advice, football phrase, and safe lunch hint", () => {
    const notes = fieldNotesForQuest("q6");
    expect(notes.map((note) => note.type)).toEqual(["Survival", "Survival", "Hint"]);
    expect(notes[1]?.content).toContain("Qual è la tua squadra del cuore?");
    expect(notes[2]?.content).toContain("Don’t eat on the church steps");
  });
  it("allows only one expanded note, and lets it collapse", () => {
    openNotes("q1");
    const lore = screen.getByRole("button", { name: /The Real Pazzi Conspiracy/ });
    const hint = screen.getByRole("button", { name: /Leap of Faith Spot/ });
    fireEvent.click(lore);
    expect(lore).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(hint);
    expect(lore).toHaveAttribute("aria-expanded", "false");
    expect(hint).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(hint);
    expect(hint).toHaveAttribute("aria-expanded", "false");
  });
  it("prepends the Assassin response only after 1000ms and clears the question", () => {
    vi.useFakeTimers();
    openNotes("q1");
    const input = screen.getByRole("textbox", { name: "Ask your guide about this spot" });
    fireEvent.change(input, { target: { value: "Tell me about the corridor" } });
    fireEvent.click(screen.getByRole("button", { name: "Send guide question" }));
    act(() => vi.advanceTimersByTime(999));
    expect(screen.queryByRole("button", { name: /The Vault Secret/ })).toBeNull();
    expect(input).toHaveValue("Tell me about the corridor");
    act(() => vi.advanceTimersByTime(1));
    const newNote = screen.getByRole("button", { name: /The Vault Secret/ });
    expect(newNote).toHaveAttribute("aria-expanded", "true");
    expect(input).toHaveValue("");
    const notes = screen.getAllByRole("button").filter((button) => button.hasAttribute("aria-expanded"));
    expect(notes[0]).toBe(newNote);
  });
  it("does not generate Assassin lore for another mission or duplicate it", () => {
    const plague = fieldNotesForQuest("q3");
    expect(prependGuideNote(plague, "q3")).toEqual(plague);
    const once = prependGuideNote(fieldNotesForQuest("q1"), "q1");
    expect(prependGuideNote(once, "q1").filter((note) => note.id === "vault")).toHaveLength(1);
  });
  it("allows each note to be marked helpful and unmarked", () => {
    openNotes("q3");
    fireEvent.click(screen.getByRole("button", { name: /Ordering Etiquette/ }));
    const helpful = screen.getByRole("button", { name: "Helpful" });
    fireEvent.click(helpful);
    expect(helpful).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(helpful);
    expect(helpful).toHaveAttribute("aria-pressed", "false");
  });
});