import { Beer, Camera, Clapperboard, CloudRain, Coffee, Compass, FlaskConical, IceCreamCone, Landmark, MessageCircle, Mountain, Palette, ShoppingBag, Sparkles, Trophy, Utensils, Wine, type LucideIcon } from "lucide-react";

// Quest cards never show photos, so each card's hero panel is identified by an
// icon derived from its tags. Rules are checked in order: the first rule whose
// keyword appears in any tag wins, and unknown tags fall back to a compass.
const RULES: { icon: LucideIcon; keywords: string[] }[] = [
  { icon: Utensils, keywords: ["food", "foodie", "gourmet", "pasta", "🍲", "🍽"] },
  { icon: IceCreamCone, keywords: ["gelato", "sweet", "🍨", "ice cream"] },
  { icon: Coffee, keywords: ["coffee", "☕", "caffè", "caffe", "espresso"] },
  { icon: Wine, keywords: ["wine", "🍷", "must-try"] },
  { icon: Beer, keywords: ["beer", "🍺", "birra"] },
  { icon: Clapperboard, keywords: ["pop culture", "🎮", "game", "movie", "film"] },
  { icon: Landmark, keywords: ["architecture", "🏛", "history", "🕰", "archaeology", "⛏", "ruins", "heritage"] },
  { icon: ShoppingBag, keywords: ["local goods", "🛍", "leather", "shop", "market", "goods"] },
  { icon: Palette, keywords: ["art", "🎨", "🖼", "painting", "marbling", "gallery", "museum"] },
  { icon: Camera, keywords: ["photo", "📸", "selfie", "picture"] },
  { icon: FlaskConical, keywords: ["science", "🧪", "perfume", "apothecary", "chemistry"] },
  { icon: Trophy, keywords: ["sport", "⚽", "football", "match"] },
  { icon: MessageCircle, keywords: ["social", "🗣", "local vibe", "🎒", "conversation"] },
  { icon: Mountain, keywords: ["scenic", "🌇", "sunset", "active", "🚶", "hike", "view"] },
  { icon: Sparkles, keywords: ["local secret", "🔥", "superstition", "🍀", "✨", "relaxed", "hidden"] },
  { icon: CloudRain, keywords: ["rain", "🌧"] },
];

export function questIcon(tags: string[]): LucideIcon {
  const haystack = tags.join(" ").toLowerCase();
  for (const rule of RULES) {
    if (rule.keywords.some((keyword) => haystack.includes(keyword))) return rule.icon;
  }
  return Compass;
}
