import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { makeBubble, makeCandidate, makeCard, makeProof, makeStamp, makeState, makeTrip, makeTripStyle, makeTrophy } from "@/test/fixtures";
import { renderWithProviders } from "@/test/utils";
import { PassportPage } from "./PassportPage";
import { QuestsPage } from "./QuestsPage";
import { TripDnaPage } from "./TripDnaPage";

vi.mock("@/lib/api", () => {
  const fns = ["getState", "getBoard", "feedback", "settings", "bubble", "trip", "undo", "dnaText", "complete", "abandon", "pin", "ask", "helpful", "archetype", "details", "proof", "unproof", "searchPlaces", "stampArt"];
  return { api: Object.fromEntries(fns.map((f) => [f, vi.fn()])), ApiError: class extends Error {}, API_URL: "", photoUrl: (t: string, n: string) => `/photos/${t}/${n}` };
});
vi.mock("@/components/quests/QuestMap", () => ({ QuestMap: () => <div data-testid="quest-map" /> }));
import { api } from "@/lib/api";

const A = vi.mocked(api);

beforeEach(() => {
  Object.values(A).forEach((f) => f.mockReset());
  A.getState.mockResolvedValue(makeState());
});

const withMission = () => makeState({ board: [], active_missions: [makeCandidate(1)], trip: makeTrip({ active_missions: ["q1"] }) });

describe("QuestsPage", () => {
  it("shows six cards: 3 safe bets, 2 tests and one 'Something new', and the mock-mode badge", async () => {
    renderWithProviders(<QuestsPage />);
    expect(await screen.findAllByTestId("role")).toHaveLength(6);
    expect(screen.getAllByTestId("role").map((r) => r.textContent)).toEqual(["exploit", "exploit", "exploit", "probe", "probe", "Something new"]);
    expect(screen.getByTestId("mock-badge")).toBeInTheDocument();
    expect(A.getBoard).not.toHaveBeenCalled(); // a board already exists
  });

  it("generates the first board when there is none yet", async () => {
    A.getState.mockResolvedValue(makeState({ board: [], board_meta: {} }));
    A.getBoard.mockResolvedValue({ board: [], board_accepted: [], meta: {}, generated: true, pregenerated: false });
    renderWithProviders(<QuestsPage />);
    await waitFor(() => expect(A.getBoard).toHaveBeenCalledWith(false));
  });

  it("declines with a reason chip, then Undo calls the backend", async () => {
    const after = makeState({ board: [2, 3, 4, 5, 6].map((i) => makeCard(i)), can_undo: true });
    A.feedback.mockResolvedValue(after);
    A.undo.mockResolvedValue(makeState());
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: /Decline/ }))[0]);
    await userEvent.click(screen.getByRole("button", { name: "Too far" }));
    expect(A.feedback).toHaveBeenCalledWith("q1", "decline", "too_far", undefined);
    await waitFor(() => expect(screen.getAllByTestId("role")).toHaveLength(5));
    await userEvent.click(await screen.findByRole("button", { name: "Undo" }));
    expect(A.undo).toHaveBeenCalled();
    await waitFor(() => expect(screen.getAllByTestId("role")).toHaveLength(6));
  });

  it("sends free-text decline reasons as custom", async () => {
    A.feedback.mockResolvedValue(makeState());
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: /Decline/ }))[1]);
    await userEvent.click(screen.getByRole("button", { name: /Add custom reason/ }));
    await userEvent.type(screen.getByLabelText("Custom reason"), "no queues please");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(A.feedback).toHaveBeenCalledWith("q2", "decline", "custom", "no queues please");
  });

  it("accepting keeps Discovery open and marks the card Accepted (DECISIONS #98)", async () => {
    A.feedback.mockResolvedValue(makeState({
      board: [1, 2, 3, 4, 5].map((i) => makeCard(i)), board_accepted: ["q1"],
      active_missions: [makeCandidate(1)], trip: makeTrip({ active_missions: ["q1"] }),
    }));
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: /Accept Mission/ }))[0]);
    expect(A.feedback).toHaveBeenCalledWith("q1", "accept", undefined, undefined);
    const done = await screen.findByTestId("accepted");
    expect(done).toHaveTextContent("Accepted");
    expect(done).toBeDisabled();
    expect(screen.getByRole("tab", { name: "Discovery" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getAllByRole("button", { name: /Accept Mission/ })).toHaveLength(4); // the other cards are unchanged
    expect(screen.getAllByRole("button", { name: /Decline/ })).toHaveLength(4); // no Decline on the accepted card
    expect(screen.getByRole("tab", { name: /Active Missions/ })).toHaveTextContent("1");
    expect(screen.queryByRole("button", { name: /Complete Mission/ })).not.toBeInTheDocument();
  });

  it("Refresh asks for a new board", async () => {
    A.getBoard.mockResolvedValue({ board: [], board_accepted: [], meta: {}, generated: true, pregenerated: false });
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Refresh/ }));
    expect(A.getBoard).toHaveBeenCalledWith(true);
  });

  it("Replan toggles a constraint through settings", async () => {
    A.settings.mockResolvedValue(makeState({ trip: makeTrip({ session_constraints: [{ text: "Raining", kind: "raining" }] }) }));
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /Replan/ }));
    await userEvent.click(screen.getByRole("button", { name: "Raining" }));
    expect(A.settings).toHaveBeenCalledWith({ add_constraint: "Raining" });
    // the bar sits behind the open sheet (Radix hides it from the accessibility tree), so look it up as hidden
    expect(await screen.findByRole("button", { name: "Remove constraint Raining", hidden: true })).toBeInTheDocument();
  });

  it("removing a constraint chip calls settings", async () => {
    A.getState.mockResolvedValue(makeState({ trip: makeTrip({ session_constraints: [{ text: "Tired", kind: "tired" }] }) }));
    A.settings.mockResolvedValue(makeState());
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove constraint Tired" }));
    expect(A.settings).toHaveBeenCalledWith({ remove_constraint: "Tired" });
  });

  it("sets the anchor by typing a place: landmarks first, then the map search", async () => {
    A.settings.mockResolvedValue(makeState());
    A.searchPlaces.mockResolvedValue([{ name: "Dihua Street", lat: 25.06, lng: 121.51, neighborhood: "Datong" }]);
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /I'm near/ }));
    await userEvent.type(screen.getByLabelText("Where are you?"), "taipei");
    const list = await screen.findByRole("list", { name: "Matching places" });
    expect(within(list).getByRole("button", { name: /Taipei 101/ })).toBeInTheDocument();
    await waitFor(() => expect(A.searchPlaces).toHaveBeenCalledWith("taipei"));
    expect(await within(list).findByRole("button", { name: /Dihua Street/ })).toBeInTheDocument();
    await userEvent.click(within(list).getByRole("button", { name: /Taipei 101/ }));
    expect(A.settings).toHaveBeenCalledWith({ anchor: { lat: 25.0339, lng: 121.5645, label: "Taipei 101" } });
  });

  it("'Use my location' asks once and lists the nearest landmarks", async () => {
    A.settings.mockResolvedValue(makeState());
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 25.037, longitude: 121.5 } } as GeolocationPosition));
    Object.defineProperty(navigator, "geolocation", { value: { getCurrentPosition }, configurable: true });
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("button", { name: /I'm near/ }));
    await userEvent.click(screen.getByRole("button", { name: /Use my location/ }));
    const near = await screen.findByRole("list", { name: "Landmarks near you" });
    const rows = within(near).getAllByRole("button");
    expect(rows[0]).toHaveTextContent("Longshan Temple"); // the closer one first, with its distance
    expect(rows[0]).toHaveTextContent("km");
    expect(getCurrentPosition).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: /exact spot/ }));
    expect(A.settings).toHaveBeenCalledWith({ anchor: { lat: 25.037, lng: 121.5, label: "My location" } });
    Reflect.deleteProperty(navigator, "geolocation");
  });

  it("completes a mission with rating, note, save-to-preferences and Pin to Showcase", async () => {
    A.getState.mockResolvedValue(withMission());
    A.complete.mockResolvedValue(makeState({ profile: { ...makeState().profile, stamps: [makeStamp(1)] } }));
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Complete Mission/ }));
    await userEvent.click(screen.getByRole("radio", { name: "5 stars" }));
    await userEvent.type(screen.getByLabelText("Personal note"), "hot springs, night views");
    await userEvent.click(screen.getByRole("button", { name: /Save to my preferences/ }));
    await userEvent.click(screen.getByRole("button", { name: /Pin to Showcase/ }));
    await userEvent.click(screen.getByRole("button", { name: "Save to Passport" }));
    expect(A.complete).toHaveBeenCalledWith("q1", { stars: 5, note: "hot springs, night views", save_pref: true, pin: true });
  });

  it("abandons a mission, asking for an optional reason", async () => {
    A.getState.mockResolvedValue(withMission());
    A.abandon.mockResolvedValue(makeState());
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    await userEvent.click(await screen.findByRole("button", { name: /Abandon Quest/ }));
    await userEvent.click(screen.getByRole("button", { name: "Not interested" }));
    expect(A.abandon).toHaveBeenCalledWith("q1", "not_interested", undefined);
  });

  it("a step is ticked only by a photo: no camera here, so the file fallback posts the photo and the selfie", async () => {
    const before = withMission();
    before.active_missions = [makeCandidate(1, { photo_prompts: ["The smoke curling up, then your face mid-wish", "b", "c"] })];
    A.getState.mockResolvedValue(before);
    const after = withMission();
    after.trip.proofs = [makeProof(1, 0)];
    A.proof.mockResolvedValue(after);
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    expect(screen.getByTestId("steps-done")).toHaveTextContent("0/3 proved");
    expect(screen.getByTestId("estimate")).toHaveTextContent("≈ 45–60 min");
    const step = await screen.findByRole("checkbox", { name: /Step A1: take a photo/ });
    expect(step).not.toBeChecked();
    expect(within(step).getByTestId("step-icon")).toBeInTheDocument(); // #101
    await userEvent.click(step);
    const sheet = await screen.findByRole("dialog", { name: "Prove it!" });
    expect(within(sheet).getByTestId("photo-prompt")).toHaveTextContent("The smoke curling up");
    expect(within(sheet).getByTestId("photo-prompt")).toHaveTextContent("then your face mid-wish");
    const post = within(sheet).getByRole("button", { name: /Post & tick/ });
    expect(post).toBeDisabled(); // the photo is required
    await userEvent.upload(within(sheet).getByLabelText("Photo of the step"), new File(["back"], "back.jpg", { type: "image/jpeg" }));
    await userEvent.upload(within(sheet).getByLabelText("Selfie"), new File(["front"], "front.jpg", { type: "image/jpeg" }));
    await waitFor(() => expect(post).toBeEnabled());
    await userEvent.click(post);
    expect(A.proof).toHaveBeenCalledWith("q1", 0, expect.stringMatching(/^data:image\/jpeg;base64,/), expect.stringMatching(/^data:image\/jpeg;base64,/));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Prove it!" })).not.toBeInTheDocument());
    expect(screen.getByRole("checkbox", { name: /Step A1: proved/ })).toBeChecked();
    expect(screen.getByTestId("steps-done")).toHaveTextContent("1/3 proved");
  });

  it("a Speak local mission shows its chip and the phrase cards under the speaking step, read aloud on tap", async () => {
    const speakSpy = vi.fn();
    class Utterance { lang = ""; rate = 1; text: string; constructor(text: string) { this.text = text; } }
    Object.assign(window, { speechSynthesis: { speak: speakSpy, cancel: vi.fn() }, SpeechSynthesisUtterance: Utterance });
    const s = withMission();
    s.active_missions = [makeCandidate(1, { talk: true, step_phrases: [{
      step: 1, local: "おすすめは何ですか？", romanised: "Osusume wa nan desu ka?", en: "What do you recommend?",
      hear_local: "これが人気ですよ。", hear_romanised: "Kore ga ninki desu yo.", hear_en: "This one is popular.", lang: "ja" }] })];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    expect(screen.getByTestId("speak-local")).toHaveTextContent("Speak local");
    const card = screen.getByTestId("phrase-card");
    expect(card).toHaveTextContent("おすすめは何ですか？");
    expect(card).toHaveTextContent("Osusume wa nan desu ka?");
    expect(within(card).getByTestId("phrase-reply")).toHaveTextContent("This one is popular.");
    await userEvent.click(within(card).getByRole("button", { name: /Hear/ }));
    expect(speakSpy).toHaveBeenCalledTimes(1);
    expect(speakSpy.mock.calls[0][0]).toMatchObject({ text: "おすすめは何ですか？", lang: "ja-JP" });
    Reflect.deleteProperty(window, "speechSynthesis");
    Reflect.deleteProperty(window, "SpeechSynthesisUtterance");
  });

  it("an active mission shows a live timer since the accept", async () => {
    const s = withMission();
    s.trip.mission_started = { q1: new Date(Date.now() - 65_000).toISOString() };
    A.getState.mockResolvedValue(s);
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    expect(await screen.findByRole("timer")).toHaveTextContent(/Active 0:01:0\d/);
  });

  it("a proved step opens its photo and can be unticked", async () => {
    const s = withMission();
    s.trip.proofs = [makeProof(1, 1)];
    A.getState.mockResolvedValue(s);
    A.unproof.mockResolvedValue(withMission());
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    await userEvent.click(await screen.findByRole("checkbox", { name: /Step B1: proved/ }));
    const dialog = await screen.findByRole("dialog", { name: "Step proved" });
    expect(within(dialog).getByRole("img", { name: "Step B1" })).toHaveAttribute("src", "/photos/trip_1/q1-s1-back-abc.jpg");
    await userEvent.click(within(dialog).getByRole("button", { name: "Swap the two photos" }));
    expect(within(dialog).getByRole("img", { name: "Step B1" })).toHaveAttribute("src", "/photos/trip_1/q1-s1-front-def.jpg");
    await userEvent.click(within(dialog).getByRole("button", { name: /Untick/ }));
    expect(A.unproof).toHaveBeenCalledWith("q1", 1);
    await waitFor(() => expect(screen.getByRole("checkbox", { name: /Step B1: take a photo/ })).not.toBeChecked());
  });

  it("Field Notes: colour-coded notes, Helpful, and Ask your guide", async () => {
    A.getState.mockResolvedValue(withMission());
    A.helpful.mockResolvedValue(makeState());
    A.ask.mockResolvedValue(makeState());
    renderWithProviders(<QuestsPage />);
    await userEvent.click(await screen.findByRole("tab", { name: /Active Missions/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Open Field Notes" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("LORE")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: /Lore 1/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: /Helpful/ }));
    expect(A.helpful).toHaveBeenCalledWith("LORE", "q1");
    await userEvent.type(within(dialog).getByLabelText("Ask your guide"), "Who built this?");
    await userEvent.click(within(dialog).getByRole("button", { name: "Send question" }));
    expect(A.ask).toHaveBeenCalledWith("q1", "Who built this?");
  });

  it("shows a backend error instead of failing silently", async () => {
    A.feedback.mockRejectedValue(new Error("quest is not on the current board"));
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: /Accept Mission/ }))[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("quest is not on the current board");
  });
});

describe("QuestsPage: Why this quest?", () => {
  it("opens a sheet with the interests, the checks and the honest 'no estimate' line", async () => {
    A.getState.mockResolvedValue(makeState({ board_meta: { board_id: 1, learner: "passthrough", audit: [
      { quest_id: "q1", status: "kept", source: "landmark", title: "Quest 1" }] } }));
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Why this quest?" }))[0]);
    const d = await screen.findByRole("dialog");
    expect(within(d).getByRole("heading", { name: "Why this quest?" })).toBeInTheDocument();
    expect(within(d).getByText(/A safe bet/)).toBeInTheDocument();
    expect(within(d).getByText("Night Markets")).toBeInTheDocument();  // the interest it came from, by name
    expect(within(d).getByText(/Fits your social battery \(needs level 2 Explorer, you chose 2 Explorer\)/)).toBeInTheDocument();
    expect(within(d).getByText(/A real place on the map: OSM 1 \(found via the built-in landmark list\)/)).toBeInTheDocument();
    expect(within(d).getByText(/Distance not checked: tell the app where you are/)).toBeInTheDocument();
    expect(within(d).getByTestId("why-estimate")).toHaveTextContent("No fit estimate yet: the “passthrough” learner is a placeholder");
  });

  it("probe cards say they are a test; a real estimate is shown as an estimate", async () => {
    const s = makeState({ board_meta: { board_id: 1, learner: "bandit", audit: [] } });
    s.board[3].p = 0.61;
    A.getState.mockResolvedValue(s);
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Why this quest?" }))[3]);
    const d = await screen.findByRole("dialog");
    expect(within(d).getByText(/A test: it explores something the guide is not sure you like yet/)).toBeInTheDocument();
    expect(within(d).getByTestId("why-estimate")).toHaveTextContent("The “bandit” learner estimates a 61% fit. It is an estimate, not a calibrated probability.");
  });

  it("marks interests that code matched from the quest's text", async () => {
    const s = makeState();
    s.board[0].candidate.inferred_bubble_ids = ["b_night_markets"];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Why this quest?" }))[0]);
    expect(within(await screen.findByRole("dialog")).getByText(/Night Markets \(matched from the quest's text\)/)).toBeInTheDocument();
  });

  it("the 'Something new' card explains that it tests a new idea and what an answer does", async () => {
    renderWithProviders(<QuestsPage />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Why this quest?" }))[5]);
    const d = await screen.findByRole("dialog");
    expect(within(d).getByText(/Something new: a test of an idea you have never mentioned \(“Hot Springs”\)/)).toBeInTheDocument();
    expect(within(d).getByText(/Hot Springs \(new\)/)).toBeInTheDocument();
  });

  it("with an anchor it names the distance, and every board card has the button", async () => {
    const s = makeState({ trip: makeTrip({ anchor: { lat: 25, lng: 121, label: "Taipei 101" } }) });
    s.board[0].candidate.distance_km = 0.4;
    A.getState.mockResolvedValue(s);
    renderWithProviders(<QuestsPage />);
    expect(await screen.findAllByRole("button", { name: "Why this quest?" })).toHaveLength(6);
    await userEvent.click(screen.getAllByRole("button", { name: "Why this quest?" })[0]);
    expect(within(await screen.findByRole("dialog")).getByText("0.4 km from Taipei 101")).toBeInTheDocument();
  });
});

describe("QuestsPage on a blank trip", () => {
  it("points to Trip DNA instead of showing an empty board", async () => {
    A.getState.mockResolvedValue(makeState({ board: [], board_meta: {}, trip: makeTrip({ bubbles: {} }), board_hint: "Add a few interests in Trip DNA first, then your guide can write quests for this trip." }));
    A.getBoard.mockResolvedValue({ board: [], board_accepted: [], meta: {}, generated: false, pregenerated: false });
    renderWithProviders(<QuestsPage />);
    expect(await screen.findByTestId("blank-trip-hint")).toHaveTextContent("Add a few interests in Trip DNA first");
    expect(screen.queryByText(/Board cleared/)).not.toBeInTheDocument();
  });
});

describe("TripDnaPage", () => {
  it("shows bubbles in theme sections with Keep / Restore / Drop actions", async () => {
    const s = makeState();
    s.trip.bubbles.b_hot_springs = makeBubble("b_hot_springs", "Hot Springs", { status: "suggested", theta: 0, origin: "ai_inferred", theme: "wellness", because: "Because you like Night Markets" });
    s.bubble_styles.b_hot_springs = { icon: "bath", color: "#0e7490", theme: "wellness", theme_color: "#0e7490" };
    A.getState.mockResolvedValue(s);
    A.bubble.mockResolvedValue(s);
    renderWithProviders(<TripDnaPage />);
    expect(await screen.findByRole("region", { name: "Wellness & Relax" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Nightlife & Social" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Other" })).toContainElement(screen.getByRole("button", { name: "Restore Avoid Tourist Traps" }));
    expect(screen.getByTestId("because")).toHaveTextContent("Because you like Night Markets");
    await userEvent.click(screen.getByRole("button", { name: "Keep Hot Springs" }));
    expect(A.bubble).toHaveBeenLastCalledWith("b_hot_springs", "keep");
    await userEvent.click(screen.getByRole("button", { name: "Restore Avoid Tourist Traps" }));
    expect(A.bubble).toHaveBeenLastCalledWith("b_avoid_tourist_traps", "restore");
  });

  it("the adaptability slider changes the trip's setting (DECISIONS #102)", async () => {
    A.getState.mockResolvedValue(makeState());
    A.settings.mockResolvedValue(makeState());
    renderWithProviders(<TripDnaPage />);
    const section = await screen.findByRole("region", { name: "How quickly should the app adapt to you?" });
    await userEvent.click(within(section).getByRole("button", { name: "Quick" }));
    expect(A.settings).toHaveBeenLastCalledWith({ adaptability: "flexible" });
  });

  it("× drops a bubble from your interests and an Undo toast brings it back", async () => {
    const dropped = makeState();
    delete dropped.trip.bubbles.b_museum_days;
    dropped.trip.dropped = ["b_museum_days"];
    A.bubble.mockResolvedValue(dropped);
    A.undo.mockResolvedValue(makeState());
    renderWithProviders(<TripDnaPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Drop Museum Days" }));
    expect(A.bubble).toHaveBeenCalledWith("b_museum_days", "drop");
    await waitFor(() => expect(screen.queryByText("Museum Days", { selector: "span" })).not.toBeInTheDocument());
    expect(await screen.findByText(/Dropped Museum Days from your interests/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(A.undo).toHaveBeenCalled();
    expect(await screen.findByText("Museum Days", { selector: "span" })).toBeInTheDocument();
  });

  it("no pill offers mute any more: drop replaces it", async () => {
    renderWithProviders(<TripDnaPage />);
    await screen.findByRole("button", { name: "Drop Night Markets" });
    expect(screen.queryByRole("button", { name: /Mute|Unmute/ })).not.toBeInTheDocument();
  });

  it("a blank trip says so instead of listing nothing", async () => {
    A.getState.mockResolvedValue(makeState({ trip: makeTrip({ bubbles: {} }) }));
    renderWithProviders(<TripDnaPage />);
    expect(await screen.findByText(/No interests yet/)).toBeInTheDocument();
  });

  it("Update DNA sends the text and reports what was found", async () => {
    A.dnaText.mockResolvedValue({ state: makeState(), added: ["Hiking Trails"], merged: [], avoided: [] });
    renderWithProviders(<TripDnaPage />);
    const button = await screen.findByRole("button", { name: /Update DNA/ });
    expect(button).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Tell your AI guide/), "I want hiking trails");
    await userEvent.click(button);
    expect(A.dnaText).toHaveBeenCalledWith("I want hiking trails");
    expect(await screen.findByText("Added: Hiking Trails")).toBeInTheDocument();
  });

  describe("voice input", () => {
    class FakeRecognition {
      static last: FakeRecognition | null = null;
      lang = ""; continuous = false; interimResults = false;
      onresult: ((e: { results: { isFinal: boolean; 0: { transcript: string } }[] }) => void) | null = null;
      onerror: ((e: { error: string }) => void) | null = null;
      onend: (() => void) | null = null;
      start = vi.fn();
      stop = vi.fn(() => this.onend?.());
      abort = vi.fn();
      constructor() { FakeRecognition.last = this; }
      say(...parts: string[]) { this.onresult?.({ results: parts.map((t) => ({ isFinal: true, 0: { transcript: t } })) }); }
    }
    const w = window as unknown as { SpeechRecognition?: unknown };
    beforeEach(() => { w.SpeechRecognition = FakeRecognition; FakeRecognition.last = null; });
    afterEach(() => { delete w.SpeechRecognition; });

    it("speech fills the box after what was typed; the user still presses Update DNA", async () => {
      A.dnaText.mockResolvedValue({ state: makeState(), added: ["Night Markets"], merged: [], avoided: [] });
      renderWithProviders(<TripDnaPage />);
      const box = await screen.findByLabelText(/Tell your AI guide/);
      await userEvent.type(box, "I like tea.");
      await userEvent.click(screen.getByRole("button", { name: "Speak instead of typing" }));
      const rec = FakeRecognition.last!;
      expect(rec.start).toHaveBeenCalled();
      expect(rec.lang).toBe("en-US");
      expect(screen.getByText(/Listening… tap ■/)).toBeInTheDocument();
      act(() => rec.say("night markets", " and temples"));
      expect(box).toHaveValue("I like tea. night markets and temples");
      expect(A.dnaText).not.toHaveBeenCalled(); // nothing is sent until the user presses Update DNA
      await userEvent.click(screen.getByRole("button", { name: "Stop voice input" }));
      expect(rec.stop).toHaveBeenCalled();
      await userEvent.click(screen.getByRole("button", { name: /Update DNA/ }));
      expect(A.dnaText).toHaveBeenCalledWith("I like tea. night markets and temples");
    });

    it("a blocked microphone shows a plain message", async () => {
      renderWithProviders(<TripDnaPage />);
      await userEvent.click(await screen.findByRole("button", { name: "Speak instead of typing" }));
      act(() => { FakeRecognition.last!.onerror?.({ error: "not-allowed" }); FakeRecognition.last!.onend?.(); });
      expect(screen.getByRole("alert")).toHaveTextContent(/Microphone access is blocked/);
      expect(screen.getByRole("button", { name: "Speak instead of typing" })).toBeInTheDocument();
    });
  });

  it("no mic button when the browser has no speech recognition", async () => {
    renderWithProviders(<TripDnaPage />);
    await screen.findByLabelText(/Tell your AI guide/);
    expect(screen.queryByRole("button", { name: "Speak instead of typing" })).toBeNull();
  });

  it("the archetype only changes when you press its button", async () => {
    const s = makeState();
    s.trip.archetype = { title: "Night Market Nomad", bio: "You love lanterns." };
    s.trip.archetype_needs_refresh = true;
    A.getState.mockResolvedValue(s);
    A.archetype.mockResolvedValue(s);
    renderWithProviders(<TripDnaPage />);
    expect(await screen.findByText("Night Market Nomad")).toBeInTheDocument();
    expect(screen.getByText("Your top interests changed. Refresh to update it.")).toBeInTheDocument();
    expect(A.archetype).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: /Refresh archetype/ }));
    expect(A.archetype).toHaveBeenCalledTimes(1);
  });

  it("About <interest> explains it in plain sentences, including whether it was sent to the AI", async () => {
    A.getState.mockResolvedValue(makeState({ board_meta: { board_id: 1, learner: "passthrough", sent_bubble_ids: ["b_night_markets"], audit: [] } }));
    renderWithProviders(<TripDnaPage />);
    await userEvent.click(await screen.findByRole("button", { name: "About Night Markets" }));
    const d = await screen.findByRole("dialog");
    expect(within(d).getByText("You told the guide about this interest.")).toBeInTheDocument();
    expect(within(d).getByText("It was part of the last request to the quest-writing AI.")).toBeInTheDocument();
    expect(within(d).getByText(/Shown under “Nightlife & Social”: only to keep the screen tidy/)).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "About Museum Days" }));
    expect(within(await screen.findByRole("dialog")).getByText("It was not part of the last request to the quest-writing AI.")).toBeInTheDocument();
  });

  it("shows the profile name and changes the social battery", async () => {
    A.settings.mockResolvedValue(makeState());
    renderWithProviders(<TripDnaPage />);
    expect(await screen.findByText("Alice M.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Observer" }));
    expect(A.settings).toHaveBeenCalledWith({ battery: 1 });
  });

  it("creates a trip with a city and loads another", async () => {
    const s = makeState();
    s.trips.push({ trip_id: "trip_2", name: "Tokyo weekend", city: "tokyo", created_at: "", n_bubbles: 5, n_stamps: 2, archetype_title: "Tokyo Wanderer", bubble_names: ["Tea Houses", "Quiet Gardens"], proofs: [] });
    A.getState.mockResolvedValue(s);
    A.trip.mockResolvedValue(s);
    renderWithProviders(<TripDnaPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Load Tokyo weekend" }));
    expect(A.trip).toHaveBeenLastCalledWith({ trip_id: "trip_2" });
    await userEvent.click(screen.getByRole("button", { name: /Create New Trip/ }));
    await userEvent.type(screen.getByLabelText(/Name/), "Weekend");
    await userEvent.selectOptions(screen.getByLabelText(/City/), "tokyo");
    await userEvent.click(screen.getByRole("button", { name: "Create trip" }));
    expect(A.trip).toHaveBeenLastCalledWith({ name: "Weekend", city: "tokyo" });  // interests come along (one set per person)
    await userEvent.click(screen.getByRole("button", { name: /Create New Trip/ }));
    expect(screen.queryByLabelText("Starting interests")).toBeNull();  // nothing to choose: no "Load from"
    expect(screen.getByText(/Your interests come with you/)).toBeInTheDocument();
  });

  it("shows the pinned stamps of every trip and city in the Traveler showcase (#133)", async () => {
    const s = makeState();
    s.profile.stamps = [makeStamp(1, { pinned: true }), makeStamp(2), makeStamp(3, { pinned: true, city: "tokyo", title: "Ramen alley" })];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<TripDnaPage />);
    const showcase = await screen.findByRole("region", { name: "Traveler showcase" });
    expect(within(showcase).getAllByTestId("stamp")).toHaveLength(2);
    expect(within(showcase).getByText("Quest 1")).toBeInTheDocument();
    expect(within(showcase).getByText("Ramen alley")).toBeInTheDocument();
    expect(within(showcase).queryByText("Quest 2")).not.toBeInTheDocument();
  });

  it("an empty showcase says how to pin", async () => {
    renderWithProviders(<TripDnaPage />);
    const showcase = await screen.findByRole("region", { name: "Traveler showcase" });
    expect(within(showcase).getByText(/Pin your favourite missions/)).toBeInTheDocument();
  });
});

describe("PassportPage", () => {
  it("lists only the stamps of the current city and opens the journal entry", async () => {
    const s = makeState();
    s.profile.stamps = [makeStamp(1), makeStamp(2, { city: "tokyo" })];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    expect(await screen.findByText("1 stamp")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open Quest 1" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Note 1")).toBeInTheDocument();
    expect(within(dialog).getByText("Taipei · A collected memory")).toBeInTheDocument();
    A.pin.mockResolvedValue(makeState());
    await userEvent.click(within(dialog).getByRole("button", { name: "Pin to Showcase" })); // back next to trophies (#133)
    expect(A.pin).toHaveBeenCalledWith("q1", true);
  });

  it("trip stamps: the Full AI picture, the seal while it is drawn, and a redraw from the journal (#126, #131)", async () => {
    const s = makeState({ stamp_art_modes: ["full"] });
    const fresh = new Date(Date.now() - 5_000).toISOString();
    s.profile.stamps = [makeStamp(1, { art: { hybrid: "stamp-q1-hybrid-old.png", full: "stamp-q1-full-def.png" } }),
      makeStamp(2, { completed_at: fresh })];
    s.stamp_styles = { q1: makeTripStyle(), q2: makeTripStyle() };
    A.getState.mockResolvedValue(s);
    A.stampArt.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    await screen.findByText("2 stamps");
    expect(screen.queryByRole("radiogroup", { name: "Stamp look" })).not.toBeInTheDocument(); // no A/B switch any more
    const grid = () => screen.getAllByTestId("stamp");
    expect(grid().map((e) => e.dataset.look)).toEqual(["full", "classic"]);
    expect(grid()[0].querySelector("img")?.getAttribute("src")).toContain("stamp-q1-full-def.png"); // never the old hybrid
    expect(within(grid()[1]).getByTestId("stamp-drawing")).toBeInTheDocument(); // being drawn: the seal pulses
    expect(grid()[1].querySelector("circle[stroke]")?.getAttribute("stroke")).toBe("#b8860b"); // the original gold seal
    await userEvent.click(screen.getByRole("button", { name: "Open Quest 1" }));
    const art = await screen.findByTestId("stamp-art");
    expect(within(art).getByText(/linocut/)).toBeInTheDocument(); // the trip's style
    await userEvent.click(within(art).getByRole("button", { name: /Draw again/ }));
    expect(A.stampArt).toHaveBeenCalledWith("q1", "full");
  });

  it("trip stamps: with the AI pictures switched off the journal offers no Draw button (#128)", async () => {
    const s = makeState({ stamp_art_modes: [] });
    s.profile.stamps = [makeStamp(1)];
    s.stamp_styles = { q1: makeTripStyle() };
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Open Quest 1" }));
    const art = await screen.findByTestId("stamp-art");
    expect(within(art).queryByRole("button", { name: /Draw/ })).not.toBeInTheDocument();
    expect(within(art).getByText(/AI stamp pictures are off/)).toBeInTheDocument();
    expect(screen.getAllByTestId("stamp")[0].dataset.look).toBe("classic");
  });

  it("empty state", async () => {
    renderWithProviders(<PassportPage />);
    expect(await screen.findByText(/No stamps yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Gallery/ }));
    expect(screen.getByTestId("gallery-empty")).toBeInTheDocument();
  });

  it("the gallery groups the trip's photos by mission and shows a past trip's photos too", async () => {
    const s = makeState();
    s.trip.proofs = [makeProof(1, 1), makeProof(2, 0, { front: null }), makeProof(1, 0)];
    s.trips.push({ trip_id: "trip_2", name: "Tokyo weekend", city: "tokyo", created_at: "", n_bubbles: 3, n_stamps: 1,
      archetype_title: null, bubble_names: [], proofs: [makeProof(7, 0)] });
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    await userEvent.click(await screen.findByRole("tab", { name: "Gallery · 3" }));
    const q1 = screen.getByRole("region", { name: "Quest 1" });
    expect(within(q1).getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(
      ["Open the photo of Step A1", "Open the photo of Step B1"]); // steps in mission order
    expect(screen.getByRole("region", { name: "Quest 2" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Tokyo weekend" }));
    expect(screen.getByRole("region", { name: "Quest 7" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Step A7" })).toHaveAttribute("src", "/photos/trip_2/q7-s0-back-abc.jpg");
  });

  it("Trophies replace the Showcase: in progress with its count, earned with its tier, and a sheet with the levels", async () => {
    const s = makeState();
    s.trophies = [makeTrophy("missions", 6, { name: "Quest Hunter" }), makeTrophy("speed", 0, { name: "Speedrunner", tiers: [1, 3, 10] }),
      makeTrophy("photos", 60, { name: "Shutterbug", tiers: [5, 20, 50], unit: "photos" })];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    const shelf = await screen.findByRole("region", { name: "Trophies" });
    expect(within(shelf).queryByRole("region", { name: "Showcase" })).not.toBeInTheDocument();
    const inProgress = within(shelf).getByRole("list", { name: "In progress" });
    expect(within(inProgress).getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(
      ["Quest Hunter: 6 of 15", "Speedrunner: 0 of 1"]); // gold is done: not in progress; closest first
    const earned = within(shelf).getByRole("list", { name: "Earned" });
    expect(within(earned).getAllByRole("button").map((b) => b.getAttribute("aria-label"))).toEqual(
      ["Shutterbug: Gold", "Quest Hunter: Silver"]);
    await userEvent.click(within(earned).getByRole("button", { name: "Quest Hunter: Silver" }));
    const sheet = await screen.findByRole("dialog", { name: "Quest Hunter" });
    const levels = within(sheet).getAllByRole("listitem");
    expect(levels[1]).toHaveTextContent("Silver · 5 missions");
    expect(levels[0]).toHaveTextContent("Bronze · 1 mission");
    expect(levels[2]).toHaveTextContent("9 to go");
  });

  it("no trophies yet: a hint instead of the earned row", async () => {
    const s = makeState();
    s.trophies = [makeTrophy("missions", 0)];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    expect(await screen.findByTestId("no-trophies")).toBeInTheDocument();
  });

  it("a journal entry shows how long the mission took", async () => {
    const s = makeState();
    s.profile.stamps = [makeStamp(1, { started_at: "2026-11-23T10:00:00+00:00", completed_at: "2026-11-23T11:05:00+00:00" })];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Open Quest 1" }));
    expect(await screen.findByTestId("done-in")).toHaveTextContent("Done in 1 h 05");
  });

  it("Finish trip opens the recap with the trip's numbers and gallery", async () => {
    const s = makeState();
    s.profile.stamps = [makeStamp(1)];
    s.trip.proofs = [makeProof(1, 0), makeProof(1, 1, { front: null }), makeProof(2, 0)];
    A.getState.mockResolvedValue(s);
    renderWithProviders(<PassportPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Finish trip" }));
    const recap = await screen.findByRole("dialog", { name: /That's a wrap, Taipei!/ });
    const summary = within(recap).getByRole("list", { name: "Trip summary" });
    expect(summary).toHaveTextContent("1stamp");
    expect(summary).toHaveTextContent("2missions in photos");
    expect(summary).toHaveTextContent("5photos");
    expect(within(recap).getByTestId("trip-gallery")).toBeInTheDocument();
    await userEvent.click(within(recap).getByRole("button", { name: "Back to my trip" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
