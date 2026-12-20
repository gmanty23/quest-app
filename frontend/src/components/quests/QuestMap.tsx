import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { MapContainer, Marker, TileLayer, useMapEvents } from "react-leaflet";
import { useMemo } from "react";
import type { Anchor, Candidate } from "@/lib/types";

function pin(kind: "discovery" | "wildcard" | "active" | "anchor", selected: boolean, approx = false) {
  const html = approx && kind === "discovery"
    ? `<div data-pin="approximate" title="approximate location" style="width:32px;height:32px;border-radius:9999px;background:rgba(255,255,255,.75);color:#c2410c;border:${selected ? 3 : 2}px dashed #c2410c;display:grid;place-items:center;box-shadow:0 4px 12px rgba(0,0,0,.15);font-size:15px">≈</div>`
    :
    kind === "wildcard"
      ? `<div data-pin="wildcard" style="width:32px;height:32px;border-radius:9999px;background:#fffbeb;color:#b45309;border:${selected ? 3 : 2}px dashed #f59e0b;display:grid;place-items:center;box-shadow:0 4px 12px rgba(0,0,0,.2);font-size:15px">✨</div>`
      : kind === "active"
      ? `<div style="width:34px;height:34px;border-radius:12px;background:#c2410c;color:#fff;display:grid;place-items:center;box-shadow:0 4px 12px rgba(0,0,0,.25);font-size:16px">★</div>`
      : kind === "anchor"
        ? `<div style="width:16px;height:16px;border-radius:9999px;background:#c2410c;border:3px solid #fff;box-shadow:0 0 0 4px rgba(194,65,12,.25)"></div>`
        : `<div style="width:32px;height:32px;border-radius:9999px;background:#fff;color:#c2410c;border:${selected ? 3 : 1.5}px solid #c2410c;display:grid;place-items:center;box-shadow:0 4px 12px rgba(0,0,0,.2);font-size:15px">📍</div>`;
  const size = kind === "anchor" ? 16 : 34;
  return L.divIcon({ html, className: "", iconSize: [size, size], iconAnchor: [size / 2, size / 2] });
}

function ClickToSetAnchor({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

interface Props {
  discovery: Candidate[];
  active: Candidate[];
  anchor: Anchor | null | undefined;
  center: Anchor | null | undefined;
  selectedId: string | null;
  onSelect: (id: string, kind: "discovery" | "active") => void;
  onPickAnchor: (lat: number, lng: number) => void;
}

/** react-leaflet + OSM tiles. Discovery pins (board) vs Active pins (missions); tap the map to set "I'm near…". */
export function QuestMap({ discovery, active, anchor, center, selectedId, onSelect, onPickAnchor }: Props) {
  const start = anchor ?? center ?? { lat: 25.0478, lng: 121.517, label: "" };
  const activeIds = useMemo(() => new Set(active.map((a) => a.quest_id)), [active]);
  return (
    <div className="quest-map isolate mx-6" data-testid="quest-map">
      <MapContainer center={[start.lat, start.lng]} zoom={13} style={{ height: "100%", width: "100%" }} scrollWheelZoom>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <ClickToSetAnchor onPick={onPickAnchor} />
        {anchor && <Marker position={[anchor.lat, anchor.lng]} icon={pin("anchor", false)} />}
        {discovery.filter((c) => c.lat != null && c.lng != null && !activeIds.has(c.quest_id)).map((c) => (
          <Marker key={c.quest_id} position={[c.lat!, c.lng!]} icon={pin(c.llm_role === "wildcard" ? "wildcard" : "discovery", selectedId === c.quest_id, !!c.place_approx)}
            eventHandlers={{ click: () => onSelect(c.quest_id, "discovery") }} />
        ))}
        {active.filter((c) => c.lat != null && c.lng != null).map((c) => (
          <Marker key={c.quest_id} position={[c.lat!, c.lng!]} icon={pin("active", selectedId === c.quest_id)}
            eventHandlers={{ click: () => onSelect(c.quest_id, "active") }} />
        ))}
      </MapContainer>
    </div>
  );
}
