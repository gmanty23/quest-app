import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { makeState } from "@/test/fixtures";
import { renderWithProviders } from "@/test/utils";
import { AppShell } from "@/components/layout/AppShell";
import { Header } from "@/components/layout/Header";
import type { Telemetry } from "@/lib/types";

vi.mock("@/lib/api", () => {
  const fns = ["getState", "getBoard", "settings", "undo", "telemetry", "reset"];
  return { api: Object.fromEntries(fns.map((f) => [f, vi.fn()])), ApiError: class extends Error {}, API_URL: "" };
});
import { api } from "@/lib/api";

const A = vi.mocked(api);

function telemetry(over: Partial<Telemetry> = {}): Telemetry {
  return {
    learner: "passthrough", learners: ["passthrough"], adaptability: "balanced", llm_mock: true, geo_mock: true, model: "mock",
    bubbles: [
      { id: "b_night_markets", name: "Night Markets", status: "active", origin: "user_explicit", theta: 0.8, sigma_theta: 0.69, v: 1, inv_sqrt_v: 1, d: 0, sent: true, theme: "nightlife", related_to: [], aliases: ["Evening Markets"] },
      { id: "b_museum_days", name: "Museum Days", status: "suggested", origin: "ai_inferred", theta: 0, sigma_theta: 0.5, v: 4, inv_sqrt_v: 0.5, d: 2, sent: false, theme: "culture", related_to: ["b_night_markets"], aliases: [] },
    ],
    last_board: { board_id: 3, learner: "passthrough", cost_usd: 0, latency_s: 0.01, prompt_version: "quest_batch.v1" },
    audit: [
      { place_query: "Taipei 101", osm_name: "Taipei 101", distance_km: 0.4, status: "kept", source: "landmark", reason: null },
      { place_query: "Atlantis", osm_name: null, distance_km: null, status: "dropped", source: null, reason: "place not found" },
    ],
    events: [
      { id: "e000003", t: "", type: "LEARNER_UPDATE", caused_by: "e000002", undone: false, summary: "demo: b_night_markets Δθ=+0.175", deltas: [{ bubble_id: "b_night_markets", dtheta: 0.175, dv: 1 }] },
      { id: "e000002", t: "", type: "FEEDBACK", caused_by: null, undone: true, summary: "decline q1 y=0.0", deltas: [] },
    ],
    n_events: 3, llm_spend: { total_cost_usd: 0.0123, n_calls: 4, by_call: { quest_batch: { calls: 4, cost_usd: 0.0123 } }, prompt_versions: ["quest_batch.v1"] },
    prompts: [{ call: "quest_batch", version: "v1", status: "draft" }], pregen_ready: false, ...over,
  };
}

function Page() {
  return <AppShell tab="quests" onTab={() => {}}><Header eyebrow="x" title="Test page" /></AppShell>;
}

beforeEach(() => {
  Object.values(A).forEach((f) => f.mockReset());
  A.getState.mockResolvedValue(makeState({ can_undo: true }));
  A.telemetry.mockResolvedValue(telemetry());
});

async function openDrawer() {
  renderWithProviders(<Page />);
  await userEvent.click(await screen.findByRole("button", { name: "Developer Mode" }));
  return await screen.findByRole("dialog");
}

describe("Developer Mode drawer", () => {
  it("is closed until the header toggle is pressed, and does not fetch telemetry before", async () => {
    renderWithProviders(<Page />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await screen.findByRole("heading", { name: "Test page" });
    expect(A.telemetry).not.toHaveBeenCalled();
  });

  it("shows the bubble state table: θ, σ(θ), v, 1/√v, d, status, sent", async () => {
    const d = await openDrawer();
    const row = await within(d).findByTestId("bubble-b_night_markets");
    expect(row).toHaveTextContent("Night Markets");
    expect(row).toHaveTextContent("0.80");
    expect(row).toHaveTextContent("0.690");
    expect(row).toHaveTextContent("✓");
    const other = within(d).getByTestId("bubble-b_museum_days");
    expect(other).toHaveTextContent("suggested");
    expect(other).toHaveTextContent("0.50");
  });

  it("shows each bubble's theme, merged aliases and the bubbles it is related to", async () => {
    const d = await openDrawer();
    const nm = await within(d).findByTestId("bubble-b_night_markets");
    expect(nm).toHaveTextContent("nightlife");
    expect(nm).toHaveTextContent("aka Evening Markets");
    expect(within(d).getByTestId("bubble-b_museum_days")).toHaveTextContent("← b_night_markets");
  });

  it("shows the verification audit (LLM place_query vs OSM name, km) and drop reasons", async () => {
    const d = await openDrawer();
    expect(await within(d).findByText("kept (landmark)")).toBeInTheDocument();
    expect(within(d).getByText("dropped: place not found")).toBeInTheDocument();
    expect(within(d).getByText("0.4")).toBeInTheDocument();
  });

  it("shows the event stream with learner deltas and strikes through undone events", async () => {
    const d = await openDrawer();
    expect(await within(d).findByText(/Δθ 0.175, Δv 1.00/)).toBeInTheDocument();
    expect(within(d).getByText("decline q1 y=0.0").closest("li")).toHaveClass("line-through");
  });

  it("shows LLM spend, MOCK flags and the draft prompt versions", async () => {
    const d = await openDrawer();
    expect(await within(d).findByText("LLM: MOCK")).toBeInTheDocument();
    expect(within(d).getByText(/\$0.0123 · 4 calls/)).toBeInTheDocument();
    expect(within(d).getByText(/quest_batch\.v1/, { selector: "li" })).toHaveTextContent("draft");
  });

  it("switches the learner and the adaptability through settings", async () => {
    A.telemetry.mockResolvedValue(telemetry({ learners: ["passthrough", "bandit"] }));
    A.settings.mockResolvedValue(makeState());
    const d = await openDrawer();
    await userEvent.selectOptions(await within(d).findByLabelText("Learner"), "bandit");
    expect(A.settings).toHaveBeenLastCalledWith({ learner: "bandit" });
    await userEvent.selectOptions(within(d).getByLabelText("Adaptability"), "flexible");
    expect(A.settings).toHaveBeenLastCalledWith({ adaptability: "flexible" });
  });

  it("Undo last feedback calls the backend and is disabled when there is nothing to undo", async () => {
    A.undo.mockResolvedValue(makeState());
    const d = await openDrawer();
    await userEvent.click(await within(d).findByRole("button", { name: /Undo last feedback/ }));
    expect(A.undo).toHaveBeenCalled();
  });

  it("Undo is disabled without feedback", async () => {
    A.getState.mockResolvedValue(makeState({ can_undo: false }));
    const d = await openDrawer();
    expect(await within(d).findByRole("button", { name: /Undo last feedback/ })).toBeDisabled();
  });

  it("Reset to seed asks for confirmation first", async () => {
    A.reset.mockResolvedValue(makeState());
    const confirm = vi.spyOn(window, "confirm");
    const d = await openDrawer();
    confirm.mockReturnValueOnce(false);
    await userEvent.click(await within(d).findByRole("button", { name: /Reset to seed/ }));
    expect(A.reset).not.toHaveBeenCalled();
    confirm.mockReturnValueOnce(true);
    await userEvent.click(within(d).getByRole("button", { name: /Reset to seed/ }));
    expect(A.reset).toHaveBeenCalledTimes(1);
    confirm.mockRestore();
  });

  it("explains that passthrough is a placeholder", async () => {
    const d = await openDrawer();
    expect(await within(d).findByText(/placeholder: no estimates, no learning/)).toBeInTheDocument();
  });

  it("shows a backend error for telemetry", async () => {
    A.telemetry.mockRejectedValue(new Error("boom"));
    const d = await openDrawer();
    expect(await within(d).findByRole("alert")).toHaveTextContent("boom");
  });
});
