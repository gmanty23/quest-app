import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type SettingsPatch } from "./api";
import type { DeclineReason, NoteType, StateView } from "./types";

export const stateKey = ["state"] as const;

/** The whole app state. Refetched on focus and every 30 s so background bubbles show up on their own. */
export function useAppState() {
  return useQuery({ queryKey: stateKey, queryFn: api.getState, refetchOnWindowFocus: true, refetchInterval: 30_000 });
}

/** A mutation whose response is the new StateView: write it straight into the cache. */
function useStateMutation<V>(fn: (v: V) => Promise<StateView>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: (s) => qc.setQueryData(stateKey, s) });
}

export const useFeedback = () =>
  useStateMutation((v: { id: string; kind: "accept" | "decline"; reason?: DeclineReason; custom_text?: string }) =>
    api.feedback(v.id, v.kind, v.reason, v.custom_text));
export const useSettings = () => useStateMutation((p: SettingsPatch) => api.settings(p));
export const useBubbleAction = () =>
  useStateMutation((v: { id: string; action: "keep" | "restore" | "drop" }) => api.bubble(v.id, v.action));
export const useTrip = () =>
  useStateMutation((b: { trip_id?: string; name?: string; city?: string }) => api.trip(b));
export const useUndo = () => useStateMutation(() => api.undo());
export const useComplete = () =>
  useStateMutation((v: { id: string; stars?: number | null; note?: string; save_pref?: boolean; pin?: boolean }) =>
    api.complete(v.id, { stars: v.stars, note: v.note, save_pref: v.save_pref, pin: v.pin }));
export const useAbandon = () =>
  useStateMutation((v: { id: string; reason?: DeclineReason; custom_text?: string }) =>
    api.abandon(v.id, v.reason, v.custom_text));
export const usePin = () => useStateMutation((v: { id: string; pinned: boolean }) => api.pin(v.id, v.pinned));
export const useAsk = () => useStateMutation((v: { quest_id: string; question: string }) => api.ask(v.quest_id, v.question));
export const useHelpful = () => useStateMutation((v: { category: NoteType; quest_id?: string }) => api.helpful(v.category, v.quest_id));
export const useProof = () =>
  useStateMutation((v: { quest_id: string; step: number; back: string; front?: string | null }) =>
    api.proof(v.quest_id, v.step, v.back, v.front));
export const useUnproof = () => useStateMutation((v: { quest_id: string; step: number }) => api.unproof(v.quest_id, v.step));
export const useArchetype = () => useStateMutation(() => api.archetype());
/** Two-stage missions (Phase 2 P4): write the full mission of one quest (once; later calls read the stored one). */
export const useDetails = () => useStateMutation((quest_id: string) => api.details(quest_id));

/** Trip DNA text: the result carries a summary (added / merged / avoided) next to the new state. */
export function useDnaText() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (text: string) => api.dnaText(text), onSuccess: (r) => qc.setQueryData(stateKey, r.state) });
}

/** Generate a new board (first one or Refresh), then reload the state that contains it. */
export function useRefreshBoard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (refresh: boolean) => api.getBoard(refresh),
    onSuccess: () => qc.invalidateQueries({ queryKey: stateKey }),
  });
}

/** Developer Mode: the AI's internal state. Only fetched while the drawer is open; refetched when the event count changes. */
export function useTelemetry(enabled: boolean, eventCount: number) {
  return useQuery({ queryKey: ["dev", eventCount], queryFn: api.telemetry, enabled, refetchInterval: enabled ? 5_000 : false });
}
export const useReset = () => useStateMutation(() => api.reset());
