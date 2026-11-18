import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { makeCandidate, makeCard } from "@/test/fixtures";
import { renderWithProviders } from "@/test/utils";
import { FieldNotesDrawer } from "./FieldNotesDrawer";
import { QuestCard } from "./QuestCard";

vi.mock("@/lib/api", () => ({ api: { ask: vi.fn(), helpful: vi.fn() }, ApiError: class extends Error {}, API_URL: "" }));

const SOURCES = [
  { id: "S1", title: "Monga (film)", url: "https://en.wikipedia.org/wiki/Monga_(film)", kind: "wikipedia" },
  { id: "S2", title: "Bopiliao Historic Block", url: "https://en.wikipedia.org/wiki/Bopiliao_Historic_Block", kind: "wikipedia" },
];

describe("Grounded missions (DECISIONS #85)", () => {
  it("shows the card's specific angle and, in the mission, the sources it was written from", async () => {
    const card = makeCard(1);
    card.candidate = { ...card.candidate, angle: "Bopiliao was a filming location of Monga (2010).", sources: SOURCES };
    render(<QuestCard card={card} bubbleNames={{}} bubbleStyles={{}} onAccept={() => {}} onDecline={() => {}} />);
    expect(screen.getByTestId("angle")).toHaveTextContent("filming location of Monga (2010)");
    await userEvent.click(screen.getByRole("button", { name: /Story & mission/ }));
    expect(screen.getByRole("link", { name: "Monga (film)" })).toHaveAttribute("href", SOURCES[0].url);
    expect(screen.getByTestId("ai-written")).toHaveTextContent("from the sources above");
  });

  it("links a Field Note to the source of its facts", async () => {
    const c = makeCandidate(1, {
      sources: SOURCES,
      field_notes: [{ type: "LORE", title: "The chase scene", text: "Shot in these alleys [S1].", phrase_zh: null, phrase_pinyin: null, phrase_en: null, source_ids: ["S1"] }],
    });
    renderWithProviders(<FieldNotesDrawer candidate={c} extraNotes={[]} onOpenChange={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: /The chase scene/ }));
    expect(screen.getByTestId("note-sources")).toHaveTextContent("Source: Monga (film)");
  });
});
