import { screen, waitFor, within } from "@testing-library/react";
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
    learner_summary: "Placeholder learner: it does NOT learn and gives NO fit estimates.", trip_name: "Taipei", feedback_count: 2,
    bubbles: [
      { id: "b_night_markets", name: "Night Markets", status: "active", origin: "user_explicit", theta: 0.8, sigma_theta: 0.69, v: 1, inv_sqrt_v: 1, d: 0, sent: true, theme: "nightlife", related_to: [], aliases: ["Evening Markets"] },
      { id: "b_night_clubs", name: "Night Clubs", status: "suggested", origin: "ai_inferred", theta: 0, sigma_theta: 0.5, v: 1, inv_sqrt_v: 1, d: 2, sent: false, theme: "nightlife", related_to: ["b_night_markets"], aliases: [] },
      { id: "b_avoid_x", name: "Avoid Crowds", status: "avoided", origin: "user_explicit", theta: -1, sigma_theta: 0.27, v: 1, inv_sqrt_v: 1, d: 0, sent: false, theme: "other", related_to: [], aliases: [] },
    ],
    last_board: { board_id: 3, learner: "passthrough", cost_usd: 0, latency_s: 0.01, prompt_version: "quest_batch.v1", scores: {} },
    pipeline: { interests_sent: 5, written: 8, kept: 6, shown: 5, dropped: [{ stage: "geocode", label: "place not found on the map", count: 1 }, { stage: "distance", label: "too far for today", count: 1 }], retry: "" },
    audit: [
      { quest_id: "q1", title: "Lanterns of Shilin", place_query: "Shilin Night Market", osm_name: "Shilin Night Market", distance_km: 0.4, status: "kept", stage: "ok", source: "landmark", reason: null, reason_plain: "Passed every check", lat: 25.08, lng: 121.52 },
      { quest_id: "q2", title: "Ghost Tour", place_query: "Atlantis", osm_name: null, distance_km: null, status: "dropped", stage: "geocode", source: null, reason: "place not found", reason_plain: "The place wasn't found on the map" },
    ],
    events: [
      { id: "e000004", t: "", type: "CONSTRAINT_ADDED", caused_by: "e000003", undone: true, summary: "+ Too far [too_far]", label: "Constraint added: “Too far” (hard filter)", kind: "constraint", deltas: [] },
      { id: "e000003", t: "", type: "FEEDBACK", caused_by: null, undone: true, summary: "decline q1 (too_far) y=None", label: "You declined “Lanterns of Shilin”: too far", kind: "feedback", deltas: [] },
      { id: "e000005", t: "", type: "LEARNER_UPDATE", caused_by: "e000002", undone: false, summary: "demo: b_night_markets Δθ=+0.175", label: "demo adjusted: “Night Markets” liking +0.17", kind: "feedback", deltas: [{ bubble_id: "b_night_markets", dtheta: 0.175, dv: 1 }] },
      { id: "e000002", t: "", type: "BOARD_SHOWN", caused_by: null, undone: false, summary: "5 cards", label: "Board #1: passthrough picked 5 of 6 verified quests", kind: "board", deltas: [] },
    ],
    n_events: 5, llm_spend: { total_cost_usd: 0.0123, n_calls: 4, by_call: { quest_batch: { calls: 3, cost_usd: 0.01 }, bubble_relate: { calls: 1, cost_usd: 0.0023 } }, prompt_versions: ["quest_batch.v1"] },
    budget_usd: 5, spent_usd: 1.25, remaining_usd: 3.75,
    prompts: [{ call: "quest_batch", version: "v1", status: "draft" }], pregen_ready: false, ...over,
  };
}

function Page() {
  return <AppShell tab="quests" onTab={() => {}}><Header eyebrow="x" title="Test page" /></AppShell>;
}

beforeEach(() => {
  Object.values(A).forEach((f) => f.mockReset());
  window.localStorage.clear();
  A.getState.mockResolvedValue(makeState({ can_undo: true }));
  A.telemetry.mockResolvedValue(telemetry());
});

async function openDrawer(tab?: string) {
  renderWithProviders(<Page />);
  return reopen(tab);
}

/** Open the drawer on the page that is already rendered (used after closing it). */
async function reopen(tab?: string) {
  await userEvent.click(await screen.findByRole("button", { name: "Developer Mode" }));
  const d = await screen.findByRole("dialog");
  if (tab) await userEvent.click(within(d).getByRole("tab", { name: tab }));
  return d;
}

async function close() {
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
}

describe("Developer Mode drawer: shell", () => {
  it("is closed until the header toggle is pressed and does not fetch before", async () => {
    renderWithProviders(<Page />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await screen.findByRole("heading", { name: "Test page" });
    expect(A.telemetry).not.toHaveBeenCalled();
  });

  it("explains itself and has five tabs, starting on Overview", async () => {
    const d = await openDrawer();
    expect(within(d).getByText(/The AI's workbench/)).toBeInTheDocument();
    expect(within(d).getAllByRole("tab").map((t) => t.textContent)).toEqual(["Overview", "Interests", "Last board", "Activity", "System"]);
    expect(within(d).getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(within(d).getByRole("tabpanel")).toBeInTheDocument();
  });

  it("arrow keys move between tabs (and wrap)", async () => {
    const d = await openDrawer();
    const overview = within(d).getByRole("tab", { name: "Overview" });
    overview.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(within(d).getByRole("tab", { name: "Interests" })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(within(d).getByRole("tab", { name: "System" })).toHaveAttribute("aria-selected", "true");
  });

  it("shows a backend error for telemetry", async () => {
    A.telemetry.mockRejectedValue(new Error("boom"));
    const d = await openDrawer();
    expect(await within(d).findByRole("alert")).toHaveTextContent("boom");
  });
});

describe("Overview", () => {
  it("answers 'is the AI learning?' honestly for the placeholder learner", async () => {
    const d = await openDrawer();
    expect(await within(d).findByTestId("learning-answer")).toHaveTextContent("No: this is the placeholder learner.");
    expect(within(d).getByText(/Placeholder learner: it does NOT learn/)).toBeInTheDocument();
    expect(within(d).getByText(/Your interests only change when you Keep, Restore, type or drop them/)).toBeInTheDocument();
  });

  it("says yes for a real learner and shows its own description", async () => {
    A.telemetry.mockResolvedValue(telemetry({ learner: "demo", learners: ["passthrough", "demo"], learner_summary: "A toy learner." }));
    const d = await openDrawer();
    expect(await within(d).findByTestId("learning-answer")).toHaveTextContent("Yes, through the “demo” learner.");
    expect(within(d).getByText("A toy learner.")).toBeInTheDocument();
    expect(within(d).queryByText(/Your interests only change when/)).not.toBeInTheDocument();
  });

  it("draws the last board as a pipeline with what was removed and why", async () => {
    const d = await openDrawer();
    const steps = await within(d).findByRole("list", { name: "How the last board was made" });
    expect(within(steps).getByTestId("step-interests_sent")).toHaveTextContent("5");
    expect(within(steps).getByTestId("step-written")).toHaveTextContent("8");
    expect(within(steps).getByTestId("step-kept")).toHaveTextContent("6");
    expect(within(steps).getByTestId("step-shown")).toHaveTextContent("5");
    const removed = within(d).getByRole("list", { name: "What the checks removed" });
    expect(within(removed).getByText("place not found on the map")).toBeInTheDocument();
    expect(within(removed).getByText("too far for today")).toBeInTheDocument();
  });

  it("says when nothing had to be removed and when there is no board yet", async () => {
    A.telemetry.mockResolvedValue(telemetry({ pipeline: { interests_sent: 5, written: 5, kept: 5, shown: 5, dropped: [], retry: "" } }));
    const d = await openDrawer();
    expect(await within(d).findByText(/Nothing had to be removed/)).toBeInTheDocument();
    expect(within(d).queryByTestId("pipeline-retry")).toBeNull();
  });

  it("explains a retry with feedback when the first batch was short", async () => {
    const retry = "Too few quests passed the checks, so the AI was asked again for 1 safe bet, told why the others were removed (it wrote 1).";
    A.telemetry.mockResolvedValue(telemetry({ pipeline: { interests_sent: 5, written: 9, kept: 5, shown: 5, dropped: [], retry } }));
    const d = await openDrawer();
    expect(await within(d).findByTestId("pipeline-retry")).toHaveTextContent("asked again for 1 safe bet");
  });

  it("no board yet", async () => {
    A.telemetry.mockResolvedValue(telemetry({ pipeline: null, audit: [] }));
    const d = await openDrawer();
    expect(await within(d).findByText(/No board yet/)).toBeInTheDocument();
  });

  it("shows mock flags, counts and cost in words", async () => {
    const d = await openDrawer();
    expect(await within(d).findByText("Simulated AI (mock)")).toBeInTheDocument();
    expect(within(d).getByText("Simulated map data (mock)")).toBeInTheDocument();
    expect(within(d).getByText("2 answers from you")).toBeInTheDocument();
    expect(within(d).getByText(/4 AI calls · \$0.0123/)).toBeInTheDocument();
    expect(within(d).getByText("You can undo your last answer")).toBeInTheDocument();
  });
});

describe("Interests", () => {
  it("shows each interest with a Liking bar and a Confidence meter in words", async () => {
    const d = await openDrawer("Interests");
    const row = within(d).getByTestId("bubble-b_night_markets");
    const liking = within(row).getByRole("meter", { name: "Liking" });
    expect(liking).toHaveAttribute("aria-valuenow", "0.8");
    expect(liking).toHaveAttribute("aria-valuetext", "Likes it, 69% fit estimate");
    expect(row).toHaveTextContent("Likes it · 69%");
    const conf = within(row).getByRole("meter", { name: "Confidence" });
    expect(conf).toHaveAttribute("aria-valuenow", "0");
    expect(row).toHaveTextContent("No evidence yet");
    expect(row).toHaveTextContent("Sent to the AI");
    expect(row).toHaveTextContent("Origin: you typed it");
    expect(row).toHaveTextContent("also called Evening Markets");
  });

  it("shows status, declines in a row, related interests and avoided ones", async () => {
    const d = await openDrawer("Interests");
    const clubs = within(d).getByTestId("bubble-b_night_clubs");
    expect(clubs).toHaveTextContent("Suggested");
    expect(clubs).toHaveTextContent("Declined 2× in a row");
    expect(clubs).toHaveTextContent("related to Night Markets");
    expect(clubs).toHaveTextContent("Not sure yet");
    expect(within(clubs).queryByText("Sent to the AI")).not.toBeInTheDocument();
    const avoided = within(d).getByTestId("bubble-b_avoid_x");
    expect(avoided).toHaveTextContent("Avoided");
    expect(within(avoided).getByRole("meter", { name: "Liking" })).toHaveAttribute("aria-valuetext", "Avoids it, 27% fit estimate");
    expect(within(d).queryByText(/Declined 0×/)).not.toBeInTheDocument();
  });

  it("explains why the confidence meters are empty while nothing is learning", async () => {
    const d = await openDrawer("Interests");
    expect(within(d).getByTestId("nothing-learns")).toHaveTextContent("nothing is learning yet");
  });

  it("fills the confidence meter once an interest has evidence, and drops the explanation", async () => {
    const t = telemetry();
    t.bubbles[0].v = 9;
    A.telemetry.mockResolvedValue(t);
    const d = await openDrawer("Interests");
    const row = await within(d).findByTestId("bubble-b_night_markets");
    expect(within(row).getByRole("meter", { name: "Confidence" })).toHaveAttribute("aria-valuenow", "3");
    expect(row).toHaveTextContent("Medium confidence");
    expect(within(d).queryByTestId("nothing-learns")).not.toBeInTheDocument();  // v > 1 somewhere: something has been learned
  });

  it("has a glossary that explains the words", async () => {
    const d = await openDrawer("Interests");
    expect(within(d).queryByRole("term")).not.toBeInTheDocument();
    await userEvent.click(within(d).getByRole("button", { name: "What do these words mean?" }));
    const g = within(d).getByLabelText("Glossary");
    expect(within(g).getByText("Liking (θ)")).toBeInTheDocument();
    expect(within(g).getByText(/after every answer that says something about your taste/)).toBeInTheDocument();
    await userEvent.click(within(d).getByRole("button", { name: "Hide" }));
    expect(within(d).queryByLabelText("Glossary")).not.toBeInTheDocument();
  });
});

describe("Simple vs Technical", () => {
  it("Simple hides raw numbers and ids; Technical shows them; the choice is remembered", async () => {
    let d = await openDrawer("Interests");
    expect(within(d).getByRole("button", { name: "Simple" })).toHaveAttribute("aria-pressed", "true");
    expect(within(d).queryByText(/σ\(θ\) 0.690/)).not.toBeInTheDocument();
    expect(within(d).queryByText(/θ 0.80/)).not.toBeInTheDocument();
    await userEvent.click(within(d).getByRole("button", { name: "Technical" }));
    expect(within(d).getByText(/b_night_markets · θ 0.80 · σ\(θ\) 0.690 · v 1.00 · 1\/√v 1.00 · d 0 · theme nightlife/)).toBeInTheDocument();
    expect(window.localStorage.getItem("dev:technical")).toBe("1");
    await close();
    d = await reopen("Interests");  // remembered across openings
    expect(within(d).getByRole("button", { name: "Technical" })).toHaveAttribute("aria-pressed", "true");
    expect(within(d).getByText(/σ\(θ\) 0.690/)).toBeInTheDocument();
    await userEvent.click(within(d).getByRole("button", { name: "Simple" }));
    expect(window.localStorage.getItem("dev:technical")).toBe("0");
  });
});

describe("Last board", () => {
  it("lists the sources the AI was given, or says that there were none", async () => {
    const base = telemetry();
    A.telemetry.mockResolvedValue(telemetry({ last_board: { ...(base.last_board as object), research: [{ id: "S1", title: "Taipei Story", url: "https://en.wikipedia.org/wiki/Taipei_Story", about: "b_movies" }] } }));
    const d = await openDrawer("Last board");
    expect(await within(d).findByRole("link", { name: "Taipei Story" })).toBeInTheDocument();
    A.telemetry.mockResolvedValue(telemetry());
  });

  it("shows how a reasoning learner reasoned", async () => {
    const base = telemetry();
    A.telemetry.mockResolvedValue(telemetry({ last_board: { ...(base.last_board as object), learner: "chain_of_thoughts",
      learner_notes: { traveller_model: "Loves street food; skips hikes.", evidence: ["Accepted the dumpling crawl (mission1)"] } } }));
    const d = await openDrawer("Last board");
    const r = await within(d).findByRole("region", { name: "How the learner reasoned" });
    expect(r).toHaveTextContent("“Loves street food; skips hikes.”");
    expect(r).toHaveTextContent("Accepted the dumpling crawl (mission1)");
    expect(within(d).getByText(/written by the “chain of thoughts” learner's pipeline/)).toBeInTheDocument();
    A.telemetry.mockResolvedValue(telemetry());
  });

  it("shows the bandit's fit, uncertainty and probe score per card (DECISIONS #104)", async () => {
    const base = telemetry();
    A.telemetry.mockResolvedValue(telemetry({ last_board: { ...(base.last_board as object), learner: "bandit",
      learner_notes: { eta: 0.35, nu: 0.45, cards: [
        { quest_id: "q1", title: "Lanterns of Shilin", role: "exploit", p: 0.69, u: 1, ucb: 1.14 },
        { quest_id: "q2", title: "Tea at Maokong", role: "probe", p: 0.5, u: 1, ucb: 0.95 },
      ] } } }));
    const d = await openDrawer("Last board");
    const r = await within(d).findByRole("region", { name: "How the bandit chose" });
    expect(r).toHaveTextContent("Lanterns of Shilin");
    expect(r).toHaveTextContent("69%");
    expect(r).toHaveTextContent("0.950");
    expect(within(d).queryByRole("region", { name: "How the learner reasoned" })).toBeNull();
    expect(within(d).queryByTestId("probe-pool")).toBeNull(); // older boards: no probe pool
    A.telemetry.mockResolvedValue(telemetry());
  });

  it("shows an active-learning strategy's rule and every quest it could test (T4, DECISIONS #106)", async () => {
    const base = telemetry();
    A.telemetry.mockResolvedValue(telemetry({ last_board: { ...(base.last_board as object), learner: "al_entropy",
      learner_notes: { eta: 0.35, nu: 0.45, strategy: "entropy", strategy_text: "Quests to test are the ones the app can predict least.",
        cards: [{ quest_id: "q2", title: "Tea at Maokong", role: "probe", p: 0.5, u: 1, ucb: 0.95, probe_score: 1 }],
        probe_pool: [
          { quest_id: "q2", title: "Tea at Maokong", p: 0.5, u: 1, ucb: 0.95, probe_score: 1, chosen: true },
          { quest_id: "q3", title: "Skyline Walk", p: 0.64, u: 0.53, ucb: 0.87, probe_score: 0.487, chosen: false },
        ] } } }));
    const d = await openDrawer("Last board");
    const r = await within(d).findByRole("region", { name: "How the bandit chose" });
    expect(r).toHaveTextContent("can predict least");
    expect(r).toHaveTextContent("1.000");
    const pool = within(r).getByTestId("probe-pool");
    expect(pool).toHaveTextContent("All 2 quests it could test (1 chosen");
    expect(pool).toHaveTextContent("✓ Tea at Maokong");
    expect(pool).toHaveTextContent("0.487");
    A.telemetry.mockResolvedValue(telemetry());
  });

  it("shows no reasoning block for learners that do not reason", async () => {
    const d = await openDrawer("Last board");
    await within(d).findByRole("region", { name: "Passed the checks" });
    expect(within(d).queryByRole("region", { name: "How the learner reasoned" })).toBeNull();
  });

  it("lists what passed, with the real place and distance, and what was removed, in plain words", async () => {
    const d = await openDrawer("Last board");
    const ok = within(d).getByRole("region", { name: "Passed the checks" });
    expect(ok).toHaveTextContent("Passed every check (1)");
    expect(ok).toHaveTextContent("Lanterns of Shilin");
    expect(ok).toHaveTextContent("found on the map as Shilin Night Market");
    expect(ok).toHaveTextContent("0.4 km from you");
    expect(ok).toHaveTextContent("via the built-in landmark list");
    const bad = within(d).getByRole("region", { name: "Removed by the checks" });
    expect(bad).toHaveTextContent("Removed by the checks (1)");
    expect(bad).toHaveTextContent("The place wasn't found on the map");
    expect(bad).toHaveTextContent("the AI proposed “Atlantis”");
    expect(within(d).queryByText(/stage geocode/)).not.toBeInTheDocument();
  });

  it("tags each quest with its role, including 'something new' and quests from the retry", async () => {
    const audit = [
      { quest_id: "q1", title: "Lanterns", place_query: "Shilin Night Market", osm_name: "Shilin", distance_km: null, status: "kept", stage: "ok", source: "landmark", reason: null, reason_plain: "ok", role: "exploit", attempt: 1 },
      { quest_id: "q9", title: "Steam", place_query: "Beitou", osm_name: "Beitou", distance_km: null, status: "kept", stage: "ok", source: "landmark", reason: null, reason_plain: "ok", role: "wildcard", attempt: 2 },
    ];
    A.telemetry.mockResolvedValue(telemetry({ audit }));
    const d = await openDrawer("Last board");
    const roles = await within(d).findAllByTestId("audit-role");
    expect(roles.map((r) => r.textContent)).toEqual(["safe bet", "something new · retry"]);
  });

  it("Technical adds stage codes, raw reasons and prompt version", async () => {
    const d = await openDrawer("Last board");
    await userEvent.click(within(d).getByRole("button", { name: "Technical" }));
    expect(within(d).getByText(/q2 · stage geocode · place not found/)).toBeInTheDocument();
    expect(within(d).getByText(/quest_batch.v1/)).toBeInTheDocument();
  });

  it("says so when there is no board", async () => {
    A.telemetry.mockResolvedValue(telemetry({ audit: [], pipeline: null }));
    const d = await openDrawer("Last board");
    expect(await within(d).findByText(/No board yet/)).toBeInTheDocument();
  });
});

describe("Activity", () => {
  it("shows readable sentences, effects nested under their cause, undone ones struck through", async () => {
    const d = await openDrawer("Activity");
    const decline = within(d).getByText("You declined “Lanterns of Shilin”: too far").closest("li")!;
    const effects = within(decline).getByRole("list", { name: "Effects" });
    expect(within(effects).getByText("Constraint added: “Too far” (hard filter)")).toBeInTheDocument();  // nested under the decline
    expect(within(d).getAllByText("undone")).toHaveLength(2);
    expect(within(d).getByText("You declined “Lanterns of Shilin”: too far")).toHaveClass("line-through");
    expect(within(d).getByText("Board #1: passthrough picked 5 of 6 verified quests")).not.toHaveClass("line-through");
    expect(within(d).queryByText(/e000003/)).not.toBeInTheDocument();  // no ids in Simple
  });

  it("an effect whose cause is not in the list stays visible on its own", async () => {
    const d = await openDrawer("Activity");
    expect(within(d).getByText("demo adjusted: “Night Markets” liking +0.17")).toBeInTheDocument();
  });

  it("Technical shows ids, causes and learner deltas", async () => {
    const d = await openDrawer("Activity");
    await userEvent.click(within(d).getByRole("button", { name: "Technical" }));
    expect(within(d).getByText(/CONSTRAINT_ADDED e000004 ← e000003/)).toBeInTheDocument();
    expect(within(d).getByText(/b_night_markets Δθ 0.175 Δv 1.00/)).toBeInTheDocument();
  });

  it("empty state", async () => {
    A.telemetry.mockResolvedValue(telemetry({ events: [] }));
    const d = await openDrawer("Activity");
    expect(await within(d).findByText("Nothing has happened yet.")).toBeInTheDocument();
  });
});

describe("Learner switch (first tab, DECISIONS #102)", () => {
  it("switches the learner from Overview, the tab Developer Mode opens on", async () => {
    A.telemetry.mockResolvedValue(telemetry({ learners: ["passthrough", "bandit", "chain_of_thoughts"] }));
    A.settings.mockResolvedValue(makeState());
    const d = await openDrawer();
    await userEvent.selectOptions(await within(d).findByLabelText("Learner"), "bandit");
    expect(A.settings).toHaveBeenLastCalledWith({ learner: "bandit" });
    const option = within(d).getByRole("option", { name: "chain of thoughts" });  // shown with spaces, sent as the id
    await userEvent.selectOptions(within(d).getByLabelText("Learner"), option);
    expect(A.settings).toHaveBeenLastCalledWith({ learner: "chain_of_thoughts" });
  });

  it("System no longer has the learner or adaptability dropdowns (adaptability lives in Trip DNA)", async () => {
    const d = await openDrawer("System");
    await within(d).findByRole("button", { name: /Undo last answer/ });
    expect(within(d).queryByLabelText("Learner")).toBeNull();
    expect(within(d).queryByLabelText("Adaptability")).toBeNull();
  });
});

describe("System", () => {
  it("Undo works and is disabled without an answer to undo", async () => {
    A.undo.mockResolvedValue(makeState());
    let d = await openDrawer("System");
    await userEvent.click(await within(d).findByRole("button", { name: /Undo last answer/ }));
    expect(A.undo).toHaveBeenCalled();
    await close();
    A.getState.mockResolvedValue(makeState({ can_undo: false }));
    await userEvent.click(await screen.findByRole("button", { name: "Developer Mode" }));
    d = await screen.findByRole("dialog");
    await userEvent.click(within(d).getByRole("tab", { name: "System" }));
    await waitFor(() => expect(within(d).getByRole("button", { name: /Undo last answer/ })).toBeDisabled());
  });

  it("Reset asks for confirmation first", async () => {
    A.reset.mockResolvedValue(makeState());
    const confirm = vi.spyOn(window, "confirm");
    const d = await openDrawer("System");
    confirm.mockReturnValueOnce(false);
    await userEvent.click(await within(d).findByRole("button", { name: /Reset to seed/ }));
    expect(A.reset).not.toHaveBeenCalled();
    confirm.mockReturnValueOnce(true);
    await userEvent.click(within(d).getByRole("button", { name: /Reset to seed/ }));
    expect(A.reset).toHaveBeenCalledTimes(1);
    confirm.mockRestore();
  });

  it("explains the AI behind the app: mock flags, spend by call as bars, prompts and what a draft is", async () => {
    const d = await openDrawer("System");
    expect(await within(d).findByText("Simulated AI (mock mode): no API calls")).toBeInTheDocument();
    expect(within(d).getByText("Simulated map data (landmark list)")).toBeInTheDocument();
    expect(within(d).getByText("No board waiting")).toBeInTheDocument();
    const calls = within(d).getByRole("list", { name: "Calls by kind" });
    expect(within(calls).getByText("quest_batch")).toBeInTheDocument();
    expect(within(calls).getByText("bubble_relate")).toBeInTheDocument();
    expect(within(d).getByText(/“Draft” means it was written by the AI assistant/)).toBeInTheDocument();
    expect(within(d).getByText("draft")).toBeInTheDocument();
  });

  it("shows the AI budget: spent of total and what is left", async () => {
    const d = await openDrawer("System");
    const b = await within(d).findByTestId("budget");
    expect(b).toHaveTextContent("Spent $1.25 of $5.00");
    expect(b).toHaveTextContent("$3.75 left");
    expect(within(b).getByRole("meter", { name: "AI budget used" })).toHaveAttribute("aria-valuenow", "1.25");
  });

  it("the AI stamp pictures switch: on by default, turning it off sends ai_stamps (#128, #131)", async () => {
    A.settings.mockResolvedValue(makeState());
    const d = await openDrawer("System");
    const sw = await within(d).findByRole("switch", { name: "AI stamp pictures" });
    expect(sw).toBeChecked();
    expect(within(d).getByText(/draws its stamp with AI in this trip's style/)).toBeInTheDocument();
    await userEvent.click(sw);
    expect(A.settings).toHaveBeenCalledWith({ ai_stamps: false });
  });

  it("warns when the AI budget is used up", async () => {
    A.telemetry.mockResolvedValue(telemetry({ spent_usd: 5, remaining_usd: 0 }));
    const d = await openDrawer("System");
    expect(await within(d).findByText(/Budget reached: real AI calls are refused/)).toBeInTheDocument();
  });
});
