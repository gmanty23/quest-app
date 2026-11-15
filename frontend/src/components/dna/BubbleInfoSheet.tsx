import { Sheet } from "@/components/ui/sheet";
import { aboutBubble } from "@/lib/explain";
import type { Bubble, ThemeInfo } from "@/lib/types";

interface Props {
  bubble: Bubble | null;
  sent: boolean;
  names: Record<string, string>;
  themes: ThemeInfo[];
  onOpenChange: (open: boolean) => void;
}

/** What the app knows about one interest, in plain sentences. */
export function BubbleInfoSheet({ bubble, sent, names, themes, onOpenChange }: Props) {
  const label = themes.find((t) => t.id === bubble?.theme)?.label;
  return (
    <Sheet open={bubble != null} onOpenChange={onOpenChange} title={bubble?.name ?? "Interest"} description="What the app knows about this interest" variant="center">
      {bubble && <ul className="list-disc space-y-1.5 pl-5 text-sm">{aboutBubble(bubble, { sent, names, themeLabel: label }).map((l) => <li key={l}>{l}</li>)}</ul>}
    </Sheet>
  );
}
