import { useState } from "react";
import { cn } from "@/lib/utils";

interface Props {
  back: string;
  front?: string | null;
  alt: string;
  /** thumb = a step's tick (no swap); tile = gallery grid; large = full view (tap the inset to swap, like BeReal). */
  size?: "thumb" | "tile" | "large";
  className?: string;
}

/** A BeReal-style picture: the back-camera photo, with the selfie as a small rounded inset in the top-left corner. */
export function BeRealPhoto({ back, front, alt, size = "tile", className }: Props) {
  const [swapped, setSwapped] = useState(false);
  const main = swapped && front ? front : back;
  const inset = front ? (swapped ? back : front) : null;
  const canSwap = size === "large" && !!front;
  return (
    <div className={cn("relative overflow-hidden bg-muted", size === "thumb" ? "aspect-square rounded-lg" : "aspect-[3/4] rounded-2xl", className)}>
      <img src={main} alt={alt} className="absolute inset-0 size-full object-cover" loading="lazy" />
      {inset && (() => {
        const cls = cn(
          "absolute overflow-hidden border-black/80 bg-muted shadow-md",
          size === "thumb" ? "left-0.5 top-0.5 w-[40%] rounded-[4px] border" : size === "tile" ? "left-2 top-2 w-[32%] rounded-lg border-2" : "left-3 top-3 w-[30%] rounded-xl border-2",
        );
        const img = <img src={inset} alt={front ? `${alt} (selfie)` : ""} className="aspect-[3/4] w-full object-cover" loading="lazy" />;
        // only the large view swaps; elsewhere the photo sits inside another button, so the inset is plain (no nested buttons)
        return canSwap ? (
          <button type="button" onClick={() => setSwapped(!swapped)} aria-label="Swap the two photos" className={cls}>{img}</button>
        ) : (
          <span className={cls}>{img}</span>
        );
      })()}
    </div>
  );
}
