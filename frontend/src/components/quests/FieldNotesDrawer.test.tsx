import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeCandidate } from "@/test/fixtures";
import { renderWithProviders } from "@/test/utils";
import { FieldNotesDrawer } from "./FieldNotesDrawer";

vi.mock("@/lib/api", () => ({ api: { ask: vi.fn(), helpful: vi.fn() }, ApiError: class extends Error {}, API_URL: "" }));

describe("FieldNotesDrawer (Phase 2 P4)", () => {
  it("shows a phrase in Traditional Chinese with pinyin and meaning, and marks the notes as AI-written", async () => {
    const c = makeCandidate(1, {
      field_notes: [
        { type: "LORE", title: "Old stones", text: "Built long ago.", phrase_zh: null, phrase_pinyin: null, phrase_en: null, source_ids: [] },
        { type: "SURVIVAL", title: "Say thank you", text: "Locals appreciate it.", phrase_zh: "謝謝", phrase_pinyin: "xièxie", phrase_en: "Thank you", source_ids: [] },
      ],
    });
    renderWithProviders(<FieldNotesDrawer candidate={c} extraNotes={[]} onOpenChange={() => {}} />);
    expect(screen.getByTestId("notes-ai-written")).toHaveTextContent("written by the AI guide");
    await userEvent.click(screen.getByRole("button", { name: /Say thank you/ }));
    const phrase = screen.getByTestId("phrase");
    expect(phrase).toHaveTextContent("謝謝");
    expect(phrase).toHaveTextContent("xièxie");
    expect(phrase).toHaveTextContent("Thank you");
    expect(phrase).toHaveTextContent("中文");  // a note without a language tag (written before #100) is Mandarin
    expect(phrase).toHaveTextContent("pinyin");
    await userEvent.click(screen.getByRole("button", { name: /Old stones/ }));
    expect(screen.queryByTestId("phrase")).not.toBeInTheDocument(); // only the open note shows; LORE has no phrase
  });

  it("labels a Tokyo phrase as Japanese with romaji (DECISIONS #100)", async () => {
    const c = makeCandidate(1, {
      field_notes: [
        { type: "SURVIVAL", title: "Before the bath", text: "Useful at the counter.", phrase_zh: "タオルをください", phrase_pinyin: "taoru o kudasai",
          phrase_en: "A towel, please", phrase_lang: "ja", source_ids: [] },
        { type: "HINT", title: "Go late", text: "Quieter after dinner.", phrase_zh: null, phrase_pinyin: null, phrase_en: null, source_ids: [] },
      ],
    });
    renderWithProviders(<FieldNotesDrawer candidate={c} extraNotes={[]} onOpenChange={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /Before the bath/ }));
    const phrase = screen.getByTestId("phrase");
    expect(phrase).toHaveTextContent("日本語");
    expect(phrase).toHaveTextContent("romaji");
    expect(phrase).not.toHaveTextContent("pinyin");
    expect(screen.getByText("タオルをください")).toHaveAttribute("lang", "ja");
  });

  it("shows any number of notes (2 to 12)", () => {
    const notes = Array.from({ length: 9 }, (_, i) => ({ type: "HINT" as const, title: `Tip ${i}`, text: "t", phrase_zh: null, phrase_pinyin: null, phrase_en: null, source_ids: [] }));
    renderWithProviders(<FieldNotesDrawer candidate={makeCandidate(1, { field_notes: notes })} extraNotes={[]} onOpenChange={() => {}} />);
    expect(screen.getAllByRole("button", { name: /Tip \d/ })).toHaveLength(9);
  });
});
