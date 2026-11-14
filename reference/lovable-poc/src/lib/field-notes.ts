import { ASSASSIN_ID } from "@/lib/quest-state";

export type FieldNote = { id: string; type: "Lore" | "Hint" | "Survival"; title: string; content: string };
export const GUIDE_DELAY_MS = 1000;
export const VAULT_NOTE: FieldNote = {
  id: "vault", type: "Lore", title: "The Vault Secret",
  content: "While the game puts the vault under the Vatican, the real Medici kept their most prized secrets in the underground tombs of San Lorenzo. Game-inspired guide lore: the secret-vault connection is fictional; San Lorenzo is a real Medici burial site.",
};

export function fieldNotesForQuest(id: string): FieldNote[] {
  if (id === ASSASSIN_ID) return [
    { id: "pazzi", type: "Lore", title: "The Real Pazzi Conspiracy", content: "Ezio's family execution in AC2 is based on the real 1478 Pazzi Conspiracy, where the Medici family was attacked during Easter Mass." },
    { id: "leap", type: "Hint", title: "Leap of Faith Spot", content: "Stand directly between the Baptistery doors and the Duomo facade for the best camera angle." },
    { id: "medici", type: "Lore", title: "Lorenzo’s Florence", content: "AC2 places Ezio alongside Lorenzo de’ Medici. Lorenzo was a real patron and political leader; the Auditore family and Assassin storyline are fictional." },
    { id: "skyline", type: "Hint", title: "Read the Skyline, Not the Rooftops", content: "Compare the Duomo and Palazzo Vecchio silhouettes with the game from public streets. Keep your Leap of Faith on camera — never climb barriers or rooftops." },
    { id: "corridor", type: "Lore", title: "A City Across Two Timelines", content: "The Vasari Corridor dates to 1565, later than Ezio’s Florentine adventures. Finding it reveals how the Medici reshaped the city after the game’s era." },
    { id: "san-lorenzo", type: "Hint", title: "Find the Medici Connection", content: "Head to San Lorenzo and look for the Medici Chapels entrance. Check opening hours and admission before entering; exterior exploration is enough for this mission." },
  ];
  if (id === "q2") return [
    { id: "importuno", type: "Lore", title: "A Talkative Local, a Lasting Profile", content: "Local legend says Michelangelo carved the profile while bored by a talkative local, sometimes described as a debtor. The attribution and the story are unverified — that is part of its mystery." },
    { id: "debtor", type: "Hint", title: "Look Below the Profile", content: "The name of the debtor is carved in the tile directly below the profile. This is a prototype clue, not a verified inscription; the trivia answer is ‘debtor’." },
    { id: "ask-local", type: "Survival", title: "Ask for Directions", content: "Ask a local: ‘Scusi, dov’è il profilo di Michelangelo?’ — ‘Excuse me, where is Michelangelo’s profile?’ Look carefully without touching the stone." },
  ];
  if (id === "q6") return [
    { id: "cash", type: "Survival", title: "Cash Only — Portate contanti", content: "Bring cash for the lunch stop in this demo: ‘Portate contanti’ means ‘Bring cash’. Actual payment options vary, so check with the vendor before ordering." },
    { id: "football", type: "Survival", title: "Your Football Icebreaker", content: "‘Qual è la tua squadra del cuore?’ — ‘Which team is closest to your heart?’ Ask permission to record the poll and let everyone pick their own Serie A favorite." },
    { id: "steps", type: "Hint", title: "Keep Lunch Off the Church Steps", content: "Don’t eat on the church steps — it can mean a fine! Follow posted rules and choose a permitted seat near the library or a café instead." },
  ];
  if (id === "q3") return [
    { id: "contagion", type: "Lore", title: "The 1630s Contagion", content: "These windows (buchette) were used by noble families to sell surplus wine tax-free without coming into contact with plague victims." },
    { id: "ordering", type: "Survival", title: "Ordering Etiquette", content: 'Ring the bell once. Have exact change ready (usually 5-8 Euros). Say: "Un bicchiere di Chianti, per favore."' },
  ];
  return [];
}

export function prependGuideNote(notes: FieldNote[], questId: string): FieldNote[] {
  if (questId !== ASSASSIN_ID) return notes;
  return [VAULT_NOTE, ...notes.filter((note) => note.id !== VAULT_NOTE.id)];
}