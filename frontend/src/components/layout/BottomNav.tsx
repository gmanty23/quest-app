import { BookOpen, Map, User } from "lucide-react";
import { cn } from "@/lib/utils";

export type TabId = "quests" | "passport" | "dna";

const TABS: { id: TabId; label: string; Icon: typeof Map }[] = [
  { id: "quests", label: "Quests", Icon: Map },
  { id: "passport", label: "Passport", Icon: BookOpen },
  { id: "dna", label: "Trip DNA", Icon: User },
];

export function BottomNav({ tab, onChange }: { tab: TabId; onChange: (t: TabId) => void }) {
  return (
    <nav
      aria-label="Main"
      className="absolute inset-x-4 bottom-4 z-30 flex rounded-3xl border-2 border-foreground bg-card p-1.5 shadow-sticker"
    >
      {TABS.map(({ id, label, Icon }) => (
        <button
          key={id}
          type="button"
          role="tab"
          aria-selected={tab === id}
          onClick={() => onChange(id)}
          className={cn(
            "flex flex-1 flex-col items-center gap-1 rounded-2xl py-2 font-display text-xs font-bold transition-all",
            tab === id ? "-rotate-2 bg-primary text-primary-foreground shadow-sticker-sm" : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Icon className="size-5" aria-hidden />
          {label}
        </button>
      ))}
    </nav>
  );
}
