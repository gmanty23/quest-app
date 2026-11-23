import type { SubquestProof } from "./types";

/** Proofs grouped by mission, missions in the order their first photo was taken, steps in mission order. */
export function groupByQuest(proofs: SubquestProof[]): { quest_id: string; title: string; place: string; proofs: SubquestProof[] }[] {
  const groups = new Map<string, { quest_id: string; title: string; place: string; proofs: SubquestProof[] }>();
  for (const p of proofs) {
    const g = groups.get(p.quest_id) ?? { quest_id: p.quest_id, title: p.quest_title || "Mission", place: p.place, proofs: [] };
    g.proofs.push(p);
    groups.set(p.quest_id, g);
  }
  for (const g of groups.values()) g.proofs.sort((a, b) => a.step - b.step);
  return [...groups.values()];
}
