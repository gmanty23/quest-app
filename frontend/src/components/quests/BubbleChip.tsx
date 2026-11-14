import { iconFor } from "@/lib/icons";

/** A small tag with the bubble's icon (icon and colour come from the backend's code lookup). */
export function BubbleChip({ name, style }: { name: string; style?: Record<string, string> }) {
  const Icon = iconFor(style?.icon);
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-primary/10 px-2.5 py-1 text-xs font-medium text-primary">
      <Icon className="size-3.5" style={{ color: style?.color }} aria-hidden />
      {name}
    </span>
  );
}
