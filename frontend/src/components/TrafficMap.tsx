"use client";
import { MapContainer, TileLayer, CircleMarker, Popup } from "react-leaflet";

const COLOR: Record<string, string> = {
  LOW: "#22c55e", MODERATE: "#eab308", HIGH: "#f97316", CRITICAL: "#ef4444",
};

export default function TrafficMap({ cameras }: { cameras: any[] }) {
  const points = cameras.filter(c => c.lat && c.lon);
  const center: [number, number] = points.length ? [points[0].lat, points[0].lon] : [20.5937, 78.9629];
  return (
    <MapContainer center={center} zoom={12} style={{ height: "100%", borderRadius: 12 }}>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
      {points.map(c => (
        <CircleMarker key={c.id} center={[c.lat, c.lon]} radius={10}
          fillColor={c.status === "ONLINE" ? (COLOR[c.congestion] || "#22c55e") : "#3b82f6"}
          color="#fff" weight={1} fillOpacity={0.85}>
          <Popup>
            <b>{c.name}</b><br />Status: {c.status}<br />Congestion: {c.congestion}<br />
            Vehicles: {c.vehicle_count}<br />Est. Speed: {c.avg_speed} km/h
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
