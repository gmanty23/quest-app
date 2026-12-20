import { rememberCities } from "./format";
import type { Anchor, BoardView, CityMatch, Destination, DnaTextResult, DeclineReason, Landmark, NoteType, StateView, Telemetry } from "./types";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Is the backend running on port 8000?");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j?.detail === "string") detail = j.detail;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(res.status, detail);
  }
  const data = (await res.json()) as T;
  rememberCities((data as Partial<StateView>)?.destinations);
  return data;
}

export interface SettingsPatch {
  battery?: 1 | 2 | 3;
  adaptability?: "rigid" | "balanced" | "flexible";
  mobility?: "neighbourhood" | "nearby" | "city" | "region";
  anchor?: Anchor | null;
  learner?: string;
  city?: string;
  display_name?: string;
  ai_stamps?: boolean; // Developer Mode: draw the AI stamp pictures on Complete
  add_constraint?: string;
  remove_constraint?: string;
}

export const api = {
  getState: () => request<StateView>("/state"),
  getBoard: (refresh = false) => request<BoardView>(`/board?refresh=${refresh}`),
  feedback: (quest_id: string, kind: "accept" | "decline", reason?: DeclineReason, custom_text?: string) =>
    request<StateView>("/feedback", "POST", { quest_id, kind, reason, custom_text }),
  settings: (patch: SettingsPatch) => request<StateView>("/settings", "POST", patch),
  bubble: (id: string, action: "keep" | "restore" | "drop") =>
    request<StateView>(`/bubbles/${encodeURIComponent(id)}/${action}`, "POST"),
  trip: (body: { trip_id?: string; name?: string; city?: string; copy_from_trip_id?: string }) =>
    request<StateView>("/trips", "POST", body),
  searchCities: (q: string) => request<CityMatch[]>(`/cities/search?q=${encodeURIComponent(q)}`),
  addCity: (c: CityMatch) => request<Destination>("/cities", "POST", c),
  undo: () => request<StateView>("/undo", "POST"),
  dnaText: (text: string) => request<DnaTextResult>("/dna/text", "POST", { text }),
  complete: (id: string, body: { stars?: number | null; note?: string; save_pref?: boolean; pin?: boolean }) =>
    request<StateView>(`/missions/${id}/complete`, "POST", body),
  abandon: (id: string, reason?: DeclineReason, custom_text?: string) =>
    request<StateView>(`/missions/${id}/abandon`, "POST", { reason, custom_text }),
  pin: (id: string, pinned: boolean) => request<StateView>(`/stamps/${id}/${pinned ? "pin" : "unpin"}`, "POST"),
  /** Draw (again) one AI picture of a stamp: one real image call in real mode. */
  stampArt: (quest_id: string, mode: "full") =>
    request<StateView>(`/stamps/${encodeURIComponent(quest_id)}/art/${mode}`, "POST"),
  ask: (quest_id: string, question: string) => request<StateView>("/field-notes/ask", "POST", { quest_id, question }),
  helpful: (category: NoteType, quest_id?: string) =>
    request<StateView>("/field-notes/helpful", "POST", { category, quest_id }),
  archetype: () => request<StateView>("/archetype", "POST"),
  details: (quest_id: string) => request<StateView>(`/quests/${encodeURIComponent(quest_id)}/details`, "POST"),
  /** BeReal step proof: data URLs of the back photo and the optional selfie. */
  proof: (quest_id: string, step: number, back: string, front?: string | null) =>
    request<StateView>(`/missions/${encodeURIComponent(quest_id)}/subquests/${step}/proof`, "POST", { back, front: front ?? null }),
  unproof: (quest_id: string, step: number) =>
    request<StateView>(`/missions/${encodeURIComponent(quest_id)}/subquests/${step}/proof`, "DELETE"),
  /** "I'm near…" search: landmarks first, then one place from the map search. */
  searchPlaces: (q: string) => request<Landmark[]>(`/places/search?q=${encodeURIComponent(q)}`),
  telemetry: () => request<Telemetry>("/dev/telemetry"),
  reset: () => request<StateView>("/dev/reset", "POST"),
};

/** The URL of a stored step photo (served by the backend from data/photos/). */
export const photoUrl = (trip_id: string, name: string) =>
  `${API_URL}/photos/${encodeURIComponent(trip_id)}/${encodeURIComponent(name)}`;
