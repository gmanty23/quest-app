import wineWindow from "@/assets/passport-wine-window.jpg";
import kyotoBadge from "@/assets/kyoto_badge.jpg.asset.json";
import corunaBadge from "@/assets/coruna_badge.jpg.asset.json";
import assassinBadge from "@/assets/assassins_badge.jpg.asset.json";
import graffitiBadge from "@/assets/grafitti_badge.jpg.asset.json";
import studentBadge from "@/assets/student_badge.jpg.asset.json";
import studentLunch from "@/assets/student_lunch.jpg.asset.json";
import boarBadge from "@/assets/boar_badge.jpg.asset.json";
import plagueBadge from "@/assets/plague_badge.jpg.asset.json";
import sunsetBadge from "@/assets/sunset_badge.jpg.asset.json";
import partyBadge from "@/assets/party_badge.jpg.asset.json";
import type { Quest } from "./quest-state";

export type StampIcon = "wine" | "coffee" | "sword" | "art" | "map" | "landmark" | "shopping";
export type MissionReflection = { note: string; rating: number; photoAdded: boolean };
export type CompletedMission = MissionReflection & {
  id: string;
  title: string;
  city: string;
  stampIcon: StampIcon;
  image: string;
  badgeImage?: string;
  imageAlt: string;
  insight: string;
  pinned: boolean;
};

export const initialCompletedMissions: CompletedMission[] = [
  { id: "demo-assassin", title: "The Assassin's Vendetta", city: "Florence", stampIcon: "sword", note: "Ezio’s skyline feels different when you’re standing beneath it. The smallest stone details were my favorite discovery.", insight: "AC2 blends real Florentine landmarks with fictional characters and events. Lorenzo de’ Medici and the Pazzi Conspiracy belong to the city’s real history.", image: assassinBadge.url, badgeImage: assassinBadge.url, imageAlt: "The Assassin’s Vendetta illustrated badge", rating: 5, photoAdded: false, pinned: false },
  { id: "demo-graffiti", title: "Michelangelo Graffiti", city: "Florence", stampIcon: "art", note: "Almost walked straight past the tiny profile. A local helped me find it — a Renaissance mystery hiding in plain sight.", insight: "The profile known as L’importuno is traditionally attributed to Michelangelo; both the attribution and the debtor story remain uncertain.", image: graffitiBadge.url, badgeImage: graffitiBadge.url, imageAlt: "Michelangelo Graffiti illustrated badge", rating: 5, photoAdded: false, pinned: false },
  { id: "demo-student", title: "Student Lunch", city: "Florence", stampIcon: "coffee", note: "Found some architecture students eating by the library! Poll results: 3 for Fiorentina, 1 for Juventus. They told me to check out the old hospital arches.", insight: "Student conversations connect everyday Florence with its architecture. Ask permission for photos, follow posted eating restrictions, and take local recommendations as a starting point for exploration.", image: studentLunch.url, badgeImage: studentBadge.url, imageAlt: "Student Lunch memory with students and an illustrated traveler in Santo Spirito", rating: 5, photoAdded: true, pinned: false },
  { id: "demo-boar", title: "The Boar", city: "Florence", stampIcon: "map", note: "One coin, one hopeful wish. Here’s to finding my way back to Florence.", insight: "Il Porcellino is a bronze wild boar. Rubbing its snout and dropping a coin through the grate is a popular good-luck tradition.", image: boarBadge.url, badgeImage: boarBadge.url, imageAlt: "The Boar illustrated badge", rating: 4, photoAdded: false, pinned: false },
  { id: "past-florence", title: "The Plague Windows", city: "Florence", stampIcon: "wine", note: "I was nervous about ordering, but ringing the bell worked perfectly!", insight: "The buchette del vino connect Florence’s wine trade with contact-reducing practices described during the seventeenth-century plague.", image: wineWindow, badgeImage: plagueBadge.url, imageAlt: "A wine window in a Florentine stone facade", rating: 5, photoAdded: true, pinned: true },
  { id: "demo-sunset", title: "Sunset View", city: "Florence", stampIcon: "map", note: "Put the phone away for the last song and watched the city turn gold.", insight: "Giuseppe Poggi designed Piazzale Michelangelo in the nineteenth century as a panoramic terrace above Florence.", image: sunsetBadge.url, badgeImage: sunsetBadge.url, imageAlt: "Florentine sunset illustrated badge", rating: 5, photoAdded: false, pinned: false },
  { id: "demo-party", title: "The Party", city: "Florence", stampIcon: "map", note: "Followed a neighborhood recommendation, found great music, and made it home with a new favorite song.", insight: "Small neighborhood music venues and student meeting places offer a different view of Florence after dark. Respect residents and plan your journey home.", image: partyBadge.url, badgeImage: partyBadge.url, imageAlt: "Party like a Florentine illustrated badge", rating: 5, photoAdded: false, pinned: false },
  { id: "past-kyoto", title: "Gion Teahouse", city: "Kyoto", stampIcon: "coffee", note: "Quiet and incredible matcha.", insight: "Traditional teahouse architecture uses wooden lattices to filter views and create privacy.", image: kyotoBadge.url, badgeImage: kyotoBadge.url, imageAlt: "Gion Teahouse Kyoto illustrated badge", rating: 5, photoAdded: false, pinned: true },
  { id: "past-coruna", title: "A Coruña Coast", city: "A Coruña", stampIcon: "map", note: "Salt wind, glass galleries, and a long walk beside the Atlantic.", insight: "A Coruña’s glass-enclosed balconies earned it the nickname ‘City of Glass’.", image: corunaBadge.url, badgeImage: corunaBadge.url, imageAlt: "Torre de Hércules A Coruña illustrated badge", rating: 5, photoAdded: false, pinned: true },
];

const questBadges: Record<string, string> = { q1: assassinBadge.url, q2: graffitiBadge.url, q3: plagueBadge.url, q6: studentBadge.url, q8: boarBadge.url, q10: sunsetBadge.url, q17: partyBadge.url };

const questInsights: Record<string, string> = {
  q1: "Piazza della Signoria has been Florence’s civic heart since the Middle Ages; its palaces and public sculptures tell the city’s political history.",
  q2: "The small profile carved into Palazzo Vecchio is traditionally attributed to Michelangelo, though its authorship remains uncertain.",
  q3: "Florence’s wine windows connect everyday life with the city’s history and contact-reducing practices during the plague.",
  q4: "Pozzetti are covered metal wells that protect gelato from light and warm air; storage alone does not guarantee artisanal quality.",
  q5: "The Uffizi began as offices for Florence’s magistrates under Cosimo I de’ Medici; its name means ‘offices’.",
  q6: "Santo Spirito’s restrained facade conceals a Renaissance interior designed by Filippo Brunelleschi.",
  q7: "Dominican friars at Santa Maria Novella cultivated medicinal herbs; their remedies helped lay the foundations of the historic pharmacy.",
  q8: "Il Porcellino is a bronze wild boar, despite its nickname meaning ‘little pig’; visitors traditionally rub its snout for luck.",
  q9: "Florence’s leatherworking tradition grew alongside its medieval craft guilds, which shaped the city’s trade and civic life.",
  q10: "Piazzale Michelangelo was designed by Giuseppe Poggi in the nineteenth century as part of Florence’s urban transformation.",
  q11: "In Italian cafés, ‘al banco’ means at the counter, where an espresso is often a brief daily ritual.",
  q12: "Mercato Centrale opened in 1874, bringing a modern iron-and-glass market hall to Florence’s historic San Lorenzo district.",
  q13: "Michelangelo designed the Laurentian Library’s dramatic vestibule; its staircase was executed by Bartolomeo Ammannati.",
  q14: "Caffè Gilli traces its history to 1733 and became part of Florence’s long tradition of literary and social café life.",
  q15: "Marbled paper patterns are made by floating colour on a liquid surface and transferring the design onto paper.",
  q17: "Neighborhood venues reveal Florence’s music and social life beyond the tourist circuit.",
  q16: "Beneath the Duomo lie the remains of Santa Reparata, Florence’s earlier cathedral, including mosaics and Brunelleschi’s tomb.",
};

function stampForQuest(quest: Quest): StampIcon {
  if (quest.id === "q1") return "sword";
  if (quest.id === "q3") return "wine";
  if (["q11", "q14"].includes(quest.id)) return "coffee";
  if (["q2", "q5", "q15"].includes(quest.id)) return "art";
  if (quest.id === "q9") return "shopping";
  if (["q7", "q13", "q16"].includes(quest.id)) return "landmark";
  return "map";
}

export function appendCompletedMission(entries: CompletedMission[], quest: Quest, reflection: MissionReflection): CompletedMission[] {
  if (entries.some((entry) => entry.id === quest.id)) return entries;
  const isWine = quest.id === "q3";
  return [...entries, {
    ...reflection, id: quest.id, title: quest.title, city: "Florence", stampIcon: stampForQuest(quest),
    ...(questBadges[quest.id] ? { badgeImage: questBadges[quest.id] } : {}),
    image: quest.id === "q6" ? studentLunch.url : isWine ? wineWindow : questBadges[quest.id] ?? quest.image,
    imageAlt: quest.id === "q6" ? "Student Lunch memory in Santo Spirito" : isWine ? "A wine window in a Florentine stone facade" : `Memory placeholder for ${quest.title}`,
    insight: questInsights[quest.id] ?? "Florence’s historic streets preserve layers of everyday life, craftsmanship, and Renaissance culture.",
    pinned: false,
  }];
}

export function togglePinned(entries: CompletedMission[], id: string): CompletedMission[] {
  return entries.map((entry) => (entry.id === id ? { ...entry, pinned: !entry.pinned } : entry));
}

export function pinnedMissions(entries: CompletedMission[]): CompletedMission[] {
  return entries.filter((entry) => entry.pinned);
}

export function journalMissions(entries: CompletedMission[]): CompletedMission[] {
  return entries.filter((entry) => entry.city === "Florence");
}
