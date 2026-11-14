import {
  Bath, Binoculars, BookOpen, Coffee, Compass, Footprints, History, Landmark, Moon, Mountain, Palette, PawPrint,
  ShoppingBag, Store, Utensils, type LucideIcon,
} from "lucide-react";

/** Backend badges.py picks an icon NAME per bubble (code lookup, never the LLM); this maps names to components. */
export const ICON_COMPONENTS: Record<string, LucideIcon> = {
  moon: Moon, utensils: Utensils, store: Store, landmark: Landmark, coffee: Coffee, footprints: Footprints,
  palette: Palette, mountain: Mountain, binoculars: Binoculars, bath: Bath, "shopping-bag": ShoppingBag,
  "paw-print": PawPrint, "book-open": BookOpen, history: History, compass: Compass,
};

export const DEFAULT_STYLE = { icon: "compass", color: "#c2410c" };

export function iconFor(name: string | undefined): LucideIcon {
  return ICON_COMPONENTS[name ?? ""] ?? Compass;
}

export function styleFor(styles: Record<string, Record<string, string>> | undefined, bubbleId: string | null | undefined) {
  return (bubbleId && styles?.[bubbleId]) || DEFAULT_STYLE;
}
