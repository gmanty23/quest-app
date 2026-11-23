import type { Landmark } from "./types";

const R = 6371;
const rad = (d: number) => (d * Math.PI) / 180;

/** Great-circle distance in km (the same formula as backend/app/verifier.haversine). */
export function haversine(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

/** The `n` city landmarks closest to a point, nearest first, each with its distance (DECISIONS #105). */
export function nearestLandmarks(lat: number, lng: number, landmarks: Landmark[], n = 5): (Landmark & { km: number })[] {
  return landmarks
    .map((l) => ({ ...l, km: haversine(lat, lng, l.lat, l.lng) }))
    .sort((a, b) => a.km - b.km)
    .slice(0, n);
}

const norm = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Landmarks whose name contains every typed word (accent- and case-insensitive), in the city file's order. */
export function filterLandmarks(query: string, landmarks: Landmark[], n = 6): Landmark[] {
  const words = norm(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  return landmarks.filter((l) => words.every((w) => norm(`${l.name} ${l.neighborhood}`).includes(w))).slice(0, n);
}

/** The browser's position, asked once when the traveller presses "Use my location" (no tracking). */
export function currentPosition(): Promise<{ lat: number; lng: number }> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      reject(new Error("This browser can't share your location."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => reject(new Error("Location is off or blocked. Type where you are instead.")),
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 60_000 },
    );
  });
}
