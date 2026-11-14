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
      className="glass shadow-soft absolute inset-x-4 bottom-4 z-30 flex rounded-3xl border border-border/60 p-1.5"
    >
      {TABS.map(({ id, label, Icon }) => (
        <button
          key={id}
          type="button"
          role="tab"
          aria-selected={tab === id}
          onClick={() => onChange(id)}
          className={cn(
            "flex flex-1 flex-col items-center gap-1 rounded-2xl py-2 text-xs font-medium transition-colors",
            tab === id ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground",
          )}
        >
          <Icon className="size-5" aria-hidden />
          {label}
        </button>
      ))}
    </nav>
  );
}
