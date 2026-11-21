import {
  Armchair, Bath, Binoculars, BookOpen, Camera, Coffee, Drama, Flame, Footprints, MapPin, MessageCircle, Mountain, Search,
  Ship, ShoppingBag, Sparkles, Ticket, TramFront, Utensils, Wine, type LucideIcon,
} from "lucide-react";

/**
 * An icon for a mission step, chosen by code from the step's wording (DECISIONS #101): the traveller sees at a glance
 * what each step asks (eat, climb, bathe, take a photo...) without reading the whole line. Never chosen by the AI.
 * Ordered rules, first match wins; whole words, case- and accent-insensitive, plurals allowed.
 */
export const STEP_RULES: [LucideIcon, string[]][] = [
  [Camera, ["photo", "photograph", "picture", "selfie", "shot"]],
  [Bath, ["bath", "bathe", "soak", "sento", "onsen", "bathhouse", "hot spring", "tub"]],
  [Flame, ["incense", "smoke"]],
  [Sparkles, ["pray", "prayer", "bow", "clap", "omikuji", "fortune", "charm", "offering", "goshuin", "wish", "ema", "rinse", "blessing"]],
  [Drama, ["kabuki", "rakugo", "noh", "kyogen", "act", "performance", "performer", "show", "theatre", "theater", "stage", "storyteller"]],
  [Coffee, ["coffee", "tea", "matcha", "cafe", "kissaten", "latte", "teahouse"]],
  [Wine, ["drink", "bar", "sake", "beer", "hoppy", "cocktail", "toast"]],
  [Ticket, ["ticket", "time slot", "book a", "reserve", "reservation", "admission"]],
  [ShoppingBag, ["buy", "shop", "shopping", "souvenir", "purchase", "capsule", "gachapon", "toy"]],
  [Utensils, ["eat", "try", "taste", "order", "snack", "food", "breakfast", "lunch", "dinner", "croquette", "skewer", "sushi",
    "omelette", "tamagoyaki", "dumpling", "stew", "crepe", "sandwich", "sweet", "daifuku", "wagashi", "cake", "bun", "noodle"]],
  [Mountain, ["climb", "summit", "hike", "stairs", "hill", "trail", "peak", "mountain"]],
  [Ship, ["boat", "ferry", "cruise", "row"]],
  [TramFront, ["ride", "lift", "train", "gondola", "tram", "monorail", "ropeway", "mrt", "metro"]],
  [BookOpen, ["read", "book", "browse", "bookshop", "story", "plaque"]],
  [MessageCircle, ["ask", "say", "talk", "chat", "greet", "tell"]],
  [Armchair, ["sit", "rest", "relax", "seat", "lie", "wait"]],
  [Binoculars, ["view", "sunset", "deck", "skyline", "observation", "panorama", "look out", "look down"]],
  [Search, ["find", "spot", "look", "search", "count", "notice", "watch", "discover", "compare", "check", "choose", "pick", "see", "learn", "meet", "observe"]],
  [Footprints, ["walk", "stroll", "wander", "cross", "enter", "follow", "pass", "start", "go", "explore", "visit", "arrive",
    "head", "exit", "continue", "return", "leave", "come", "loop", "stop", "turn"]],
];

export const DEFAULT_STEP_ICON: LucideIcon = MapPin;

const norm = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

const COMPILED: [LucideIcon, RegExp][] = STEP_RULES.map(([icon, words]) => [
  icon,
  new RegExp(`\\b(?:${words.map((w) => norm(w).replace(/ /g, "\\s+")).join("|")})(?:s|es)?\\b`),
]);

export function stepIcon(text: string): LucideIcon {
  const t = norm(text);
  return COMPILED.find(([, re]) => re.test(t))?.[0] ?? DEFAULT_STEP_ICON;
}
