export type Quest = {
  id: string;
  image: string;
  title: string;
  tags: string[];
  main: string;
  subquests: string[];
};

const img = (id: string) => `https://images.unsplash.com/photo-${id}?w=800&q=70&auto=format&fit=crop`;
const pics = ["1541370976299-4d24ebbc9077", "1516483638261-f4dbaf036963", "1534445867742-43195f401b6c", "1476362174823-3a23f4aa6d76", "1528114039593-4366cc08227d", "1557093793-e196ae071479", "1552832230-c0197dd311b5", "1531572753322-ad063cecc140", "1502602898657-3e91760cbb34", "1501594907352-04cda38ebc29"];

export const TRIVIA_SUBQUEST = "Trivia Gate: Who did Michelangelo carve?";

const raw: Omit<Quest, "id" | "image">[] = [
  { title: "The Assassin’s Vendetta", tags: ["🎮 Pop Culture", "🏛️ Architecture"], main: "Trace Ezio Auditore’s path through Renaissance Florence.", subquests: ["Find the execution spot in Piazza della Signoria", "Take a Leap of Faith photo at the Duomo", "Find the Vasari Corridor on Ponte Vecchio", "Compare San Lorenzo with the Medici landmarks in AC2", "Spot the fortified silhouette of Palazzo Vecchio"] },
  { title: "The Michelangelo Graffiti", tags: ["🔥 Local Secret", "🎨 Art Lover"], main: "Find the famous vandalism.", subquests: [TRIVIA_SUBQUEST, "Mimic the expression for a selfie"] },
  { title: "The Plague Windows", tags: ["🍷 Must-Try", "🕰️ History"], main: "Order wine like it is the 17th-century.", subquests: ["Find a buchetta del vino in Santo Spirito", "Order Chianti using the audio phrase", "Toast a stranger"] },
  { title: "Gelato Purist", tags: ["🍨 Sweet Tooth", "🚫 Avoid Tourist Traps"], main: "Spot authentic artisanal gelato — no bright colors allowed.", subquests: ["Find gelato hidden in metal pozzetti", "Order a classic unmasked flavor"] },
  { title: "The Uffizi Survivor", tags: ["🖼️ Art Buff", "🧘 Relaxed Pace"], main: "Navigate the museum without art exhaustion.", subquests: ["Find a Renaissance masterpiece (Botticelli)", "Find a Baroque painting (Caravaggio)", "Find a Roman marble bust"] },
  { title: "Eat like a Local Student", tags: ["🎒 Local Vibe", "⚽ Social"], main: "Share a schiacciata and discover student life beyond the tourist trail.", subquests: ["Buy a schiacciata and find a permitted lunch spot near the library", "Introduce yourself to students and ask what they are studying", "Run a soccer poll: ask locals their favorite Serie A team", "Take a selfie with the students (ask permission first)", "Ask for their favorite hidden architecture spot"] },
  { title: "The Monks’ Perfume", tags: ["🧪 Science", "✨ Relaxed Pace"], main: "Visit the oldest pharmacy.", subquests: ["Find the unmarked entrance", "Identify the 14th-century frescoes", "Smell the original 1533 Queen Catherine formula"] },
  { title: "The Boar’s Luck", tags: ["📸 Tourist Classic", "🍀 Superstition"], main: "Ensure your return to Florence.", subquests: ["Find Il Porcellino", "Rub the snout", "Drop a coin through the grate"] },
  { title: "Artisan Leather Hunt", tags: ["🛍️ Local Goods", "🧵 Artisan"], main: "Navigate the leather district.", subquests: ["Cross the Arno to Oltrarno", "Find Scuola del Cuoio", "Ask an artisan how long a piece took to make"] },
  { title: "Piazzale Michelangelo Sunset", tags: ["🌇 Scenic", "🚶 Active"], main: "Experience the classic sunset.", subquests: ["Hike the Poggi ramps", "Secure a spot 30 mins early", "Listen to a busker without taking a photo"] },
  { title: "Calcio e Caffè", tags: ["⚽ Sports", "🗣️ Social"], main: "Talk local football.", subquests: ["Go to a neighborhood bar away from the center", "Order an espresso al banco", "Ask the barista if they support Fiorentina (Viola)"] },
];

const rainRaw: Omit<Quest, "id" | "image">[] = [
  { title: "The Gourmet Sanctuary", tags: ["🌧️ Rain Safe", "🍲 Foodie"], main: "Escape the rain in the Mercato Centrale.", subquests: ["Navigate to the upstairs food court", "Order fresh pici pasta", "Sit at a shared table and talk to a local"] },
  { title: "Michelangelo’s Flowing Stairs", tags: ["🌧️ Rain Safe", "🏛️ Architecture"], main: "Find the Laurentian Library.", subquests: ["Enter the cloisters of San Lorenzo", "Observe the lava-like stone staircase", "Find the chained reading desks"] },
  { title: "The 1733 Time Capsule", tags: ["🌧️ Rain Safe", "☕ Leisure"], main: "Wait out the downpour at Caffè Gilli.", subquests: ["Get a booth in Piazza della Repubblica", "Order a thick cioccolata calda", "Photograph the glowing carousel outside"] },
  { title: "The Water Canvas", tags: ["🌧️ Rain Safe", "🎨 Artisan"], main: "Discover Florentine paper marbling.", subquests: ["Find a traditional paper shop", "Watch the artisan float ink on water", "Ask how long the paper takes to dry"] },
  { title: "The Submerged Cathedral", tags: ["🌧️ Rain Safe", "⛏️ Archaeology"], main: "Explore ruins beneath the Duomo.", subquests: ["Descend into the crypt", "Locate the 400 AD mosaic floors", "Find Brunelleschi’s tomb"] },
];

const rainPics = ["1414235077428-338989a2e8c0", "1524995997946-a1c2e315a42f", "1495474472287-4d71bcdd2085", "1507842217343-583bb7270b66", "1552832230-c0197dd311b5"];

export const RAIN_IDS = ["q12", "q13", "q14", "q15", "q16"];

export const QUESTS: Quest[] = [
  ...raw.map((q, i) => ({ ...q, id: `q${i + 1}`, image: img(pics[i % pics.length] ?? pics[0] ?? "") })),
  ...rainRaw.map((q, i) => ({ ...q, id: `q${raw.length + i + 1}`, image: img(rainPics[i % rainPics.length] ?? rainPics[0] ?? "") })),
  { id: "q17", image: img(pics[5] ?? ""), title: "Party like a Florentine", tags: ["🎶 Nightlife", "🚫 Avoid Tourist Traps"], main: "Experience the local nightlife away from the tourist traps.", subquests: ["Ask a local for their favorite neighborhood music venue", "Find a live set or DJ night away from the busiest tourist streets", "Start a conversation and plan a safe journey home"] },
];

export const RAIN_QUESTS: Quest[] = QUESTS.filter((q) => RAIN_IDS.includes(q.id));

export const UFFIZI_ID = "q5";
export const EXTRA_ART_STYLE = "Find a Gothic altarpiece";

export const LEATHER_ID = "q9";
export const ASSASSIN_ID = "q1";
export const ASSASSIN_EXTRAS = ["Find the Auditore crest hidden on the palazzo wall", "Locate the secret blacksmith alley"];

export type QuestState = {
  deck: Quest[];
  activeQuests: Quest[];
  checked: Record<string, string[]>;
  seen: string[];
  retired: string[];
};

// Fast Refresh can retain the previous reducer shape in an already-open preview.
export type LegacyQuestState = Omit<QuestState, "activeQuests" | "checked"> & {
  accepted: Quest | null;
  checked: string[];
};

export function normalizeQuestState(state: QuestState | LegacyQuestState): QuestState {
  if ("activeQuests" in state && Array.isArray(state.activeQuests) && !Array.isArray(state.checked)) return state;
  const accepted = "accepted" in state ? state.accepted : null;
  return {
    ...state,
    activeQuests: accepted ? [accepted] : [],
    checked: accepted && Array.isArray(state.checked) ? { [accepted.id]: state.checked } : {},
  };
}

export const BOARD_SIZE = 5;
export const REFRESH_DELAY_MS = 1000;
const firstFive = ["q7", "q1", "q2", "q4", "q5"].flatMap((id) => QUESTS.filter((quest) => quest.id === id));
export const initialQuestState: QuestState = { deck: firstFive, activeQuests: [], checked: {}, seen: firstFive.map((q) => q.id), retired: [] };

function available(state: QuestState): Quest[] {
  const out = new Set([...state.retired, ...state.deck.map((q) => q.id), ...state.activeQuests.map((q) => q.id)]);
  return QUESTS.filter((q) => !out.has(q.id));
}
function replenish(state: QuestState): QuestState {
  if (state.deck.length >= BOARD_SIZE) return state;
  const pool = available(state);
  const next = pool.find((q) => !state.seen.includes(q.id)) ?? pool[0];
  if (!next) return state;
  return { ...state, deck: [...state.deck, next], seen: state.seen.includes(next.id) ? state.seen : [...state.seen, next.id] };
}

export type QuestAction =
  | { type: "accept"; id: string }
  | { type: "shuffle"; id: string }
  | { type: "toggle"; id: string; subquest: string }
  | { type: "moreArt"; id: string }
  | { type: "abandon"; id: string }
  | { type: "decline"; id: string }
  | { type: "refresh" }
  | { type: "moreAssassin"; id: string }
  | { type: "complete"; id: string }
  | { type: "rain" };

export function questReducer(previousState: QuestState | LegacyQuestState, action: QuestAction): QuestState {
  const state = normalizeQuestState(previousState);
  switch (action.type) {
    case "accept": {
      const quest = state.deck.find((q) => q.id === action.id);
      if (!quest || state.activeQuests.some((q) => q.id === quest.id)) return state;
      const retired = Array.from(new Set([...state.retired, quest.id]));
      return replenish({ ...state, deck: state.deck.filter((q) => q.id !== quest.id), retired, activeQuests: [...state.activeQuests, { ...quest, subquests: [...quest.subquests] }], checked: { ...state.checked, [quest.id]: [] } });
    }
    case "shuffle": {
      const quest = state.deck.find((q) => q.id === action.id);
      if (!quest) return state;
      return { ...state, deck: [...state.deck.filter((q) => q.id !== action.id), quest] };
    }
    case "toggle": {
      if (!state.activeQuests.find((q) => q.id === action.id)?.subquests.includes(action.subquest)) return state;
      const checked = state.checked[action.id] ?? [];
      const on = checked.includes(action.subquest);
      return { ...state, checked: { ...state.checked, [action.id]: on ? checked.filter((s) => s !== action.subquest) : [...checked, action.subquest] } };
    }
    case "moreArt": {
      const a = state.activeQuests.find((q) => q.id === action.id);
      if (!a || a.id !== UFFIZI_ID || a.subquests.includes(EXTRA_ART_STYLE)) return state;
      return { ...state, activeQuests: state.activeQuests.map((q) => q.id === a.id ? { ...a, subquests: [...a.subquests, EXTRA_ART_STYLE] } : q) };
    }
    case "decline":
      return replenish({ ...state, deck: state.deck.filter((q) => q.id !== action.id) });
    case "refresh": {
      const pool = available(state);
      const ordered = [...pool.filter((q) => !state.seen.includes(q.id)), ...pool.filter((q) => state.seen.includes(q.id))];
      if (ordered.length === 0) return state;
      const fresh = ordered.slice(0, BOARD_SIZE);
      const deck = [...fresh, ...state.deck.slice(0, BOARD_SIZE - fresh.length)];
      return { ...state, deck, seen: Array.from(new Set([...state.seen, ...fresh.map((q) => q.id)])) };
    }
    case "moreAssassin": {
      const a = state.activeQuests.find((q) => q.id === action.id);
      if (!a || a.id !== ASSASSIN_ID || ASSASSIN_EXTRAS.some((extra) => a.subquests.includes(extra))) return state;
      return { ...state, activeQuests: state.activeQuests.map((q) => q.id === a.id ? { ...a, subquests: [...a.subquests, ...ASSASSIN_EXTRAS] } : q) };
    }
    case "rain":
      return { ...state, deck: RAIN_QUESTS.filter((q) => !state.activeQuests.some((active) => active.id === q.id)).map((q) => ({ ...q, subquests: [...q.subquests] })), seen: Array.from(new Set([...state.seen, ...RAIN_IDS])) };
    case "complete":
    case "abandon": {
      const checked = { ...state.checked };
      delete checked[action.id];
      return { ...state, activeQuests: state.activeQuests.filter((q) => q.id !== action.id), checked };
    }
  }
}
