import { useEffect, useRef } from "react";
import { useToast } from "@/components/Toast";
import { useAppState } from "@/lib/queries";
import { newlyEarned, trophyToast } from "@/lib/trophies";
import type { Trophy } from "@/lib/types";

/** A "New trophy!" toast whenever a tier is reached (after a complete or a photo). Silent on the first load. */
export function TrophyWatch() {
  const { data } = useAppState();
  const toast = useToast();
  const prev = useRef<Trophy[] | undefined>(undefined);
  useEffect(() => {
    const now = data?.trophies;
    if (!now) return;
    const text = trophyToast(newlyEarned(prev.current, now));
    if (text) toast.show({ text, ms: 8000 });
    prev.current = now;
  }, [data?.trophies, toast]);
  return null;
}
