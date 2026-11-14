import { MapPin, Star, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Quest } from "@/lib/quest-state";
import type { ReactNode } from "react";
import { questMapPosition } from "@/lib/quest-map-state";

export function QuestMap({ quests, activeQuests, selectedId, onSelect, onClose, preview }: {
  quests: Quest[];
  activeQuests: Quest[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onClose: () => void;
  preview: ReactNode;
}) {
  const activeIds = new Set(activeQuests.map((quest) => quest.id));
  const mapQuests = [...quests.filter((quest) => !activeIds.has(quest.id)), ...activeQuests];
  return (
    <section aria-label="Florence quest map simulation" className="quest-map relative -mx-6 overflow-hidden">
      <svg viewBox="0 0 440 560" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full" aria-hidden="true">
        <defs>
          <pattern id="florence-blocks" width="56" height="62" patternTransform="rotate(-19)" patternUnits="userSpaceOnUse">
            <rect width="56" height="62" className="map-ground" />
            <rect x="6" y="6" width="42" height="48" rx="3" className="map-block" />
            <path d="M27 6V54M6 30H48" className="map-courtyard" strokeWidth="3" />
          </pattern>
        </defs>
        <rect width="440" height="560" fill="url(#florence-blocks)" />
        <path d="M-30 361C75 330 107 370 175 392S340 381 470 446" className="map-river" fill="none" strokeWidth="48" />
        <g className="map-road" fill="none" strokeWidth="12">
          <path d="M-20 154L192 215 458 96M121-20L192 215 258 370 313 580M-20 275L192 215 426 290M40 560L142 405 259 315 440 172" />
          <path d="M31 74L290 165 409 236M-10 481L142 405M192 215L271 88 323-10" strokeWidth="7" />
          <path d="M142 366L143 431M257 369L256 434M344 386L340 450" strokeWidth="11" />
        </g>
        <g className="map-landmark">
          <rect x="196" y="158" width="22" height="55" rx="6" transform="rotate(23 207 186)" />
          <rect x="259" y="310" width="25" height="29" rx="2" />
          <rect x="162" y="401" width="55" height="18" rx="2" />
        </g>
        <g className="map-label" fontSize="10" fontFamily="Manrope, sans-serif" textAnchor="middle">
          <text x="234" y="144">Santa Maria del Fiore</text>
          <text x="288" y="354">Piazza della Signoria</text>
          <text x="200" y="450">Ponte Vecchio</text>
          <text x="72" y="380" transform="rotate(10 72 380)">Arno</text>
          <text x="94" y="111">San Lorenzo</text>
          <text x="75" y="495">Oltrarno</text>
        </g>
      </svg>
      <div className="glass absolute left-4 top-4 rounded-full border border-border/60 px-3 py-1.5 text-[10px] font-semibold text-muted-foreground">Firenze · Simulated map</div>
      <div role="img" aria-label="You are here" className="absolute left-1/2 top-[46%] -translate-x-1/2 -translate-y-1/2">
        <span className="absolute -inset-2 animate-ping rounded-full bg-primary/20 motion-reduce:animate-none" />
        <span className="relative block h-4 w-4 rounded-full border-[3px] border-card bg-primary shadow-soft" />
      </div>
      {mapQuests.map((quest) => {
        const position = questMapPosition(quest.id);
        const active = activeIds.has(quest.id);
        return <Button key={quest.id} variant={active ? "default" : "outline"} size="icon" aria-label={`Preview ${active ? "active" : "discovery"} mission: ${quest.title}`} aria-pressed={selectedId === quest.id} title={`${active ? "Active" : "Discovery"}: ${quest.title}`} onClick={() => onSelect(quest.id)} style={{ left: `${position.x}%`, top: `${position.y}%` }} className={`absolute z-10 h-11 w-11 -translate-x-1/2 -translate-y-1/2 rounded-2xl shadow-soft ${active ? "border border-primary bg-primary text-primary-foreground hover:bg-primary/90" : "glass border-primary/30 text-primary hover:bg-card"} ${selectedId === quest.id ? "ring-2 ring-primary ring-offset-2 ring-offset-background" : ""}`}>
          {active ? <Star size={21} className="fill-current" /> : <MapPin size={21} />}
        </Button>;
      })}
      {preview && (
        <div role="dialog" aria-label="Quest preview" className="absolute inset-x-4 bottom-28 z-30 max-h-[calc(100%-32px)] overflow-y-auto rounded-3xl shadow-soft animate-in slide-in-from-bottom-8 fade-in motion-reduce:animate-none">
          <Button variant="outline" size="icon" aria-label="Close quest preview" onClick={onClose} className="glass absolute right-3 top-3 z-10 h-8 w-8 rounded-full"><X size={16} /></Button>
          {preview}
        </div>
      )}
    </section>
  );
}