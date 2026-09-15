"use client";
import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import KpiCard from "@/components/KpiCard";
import { Camera, Car, Gauge, Activity, AlertTriangle, Siren } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend } from "recharts";

const TrafficMap = dynamic(() => import("@/components/TrafficMap"), { ssr: false });

const CONGESTION_COLORS: Record<string, string> = {
  LOW: "#22c55e", MODERATE: "#eab308", HIGH: "#f97316", CRITICAL: "#ef4444",
};

export default function Dashboard() {
  const [live, setLive] = useState<any[]>([]);
  const [vehicles, setVehicles] = useState<any>(null);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [prediction, setPrediction] = useState<any>(null);
  const [signal, setSignal] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);

  useEffect(() => {
    const load = () => Promise.allSettled([
      api.get("/api/traffic/live"), api.get("/api/vehicles"),
      api.get("/api/alerts"), api.get("/api/congestion/prediction"),
      api.get("/api/signal/recommendation"), api.get("/api/traffic/history?days=1"),
    ]).then(([l, v, a, p, s, h]: any) => {
      if (l.status === "fulfilled") setLive(l.value.data);
      if (v.status === "fulfilled") setVehicles(v.value.data);
      if (a.status === "fulfilled") setAlerts(a.value.data);
      if (p.status === "fulfilled") setPrediction(p.value.data);
      if (s.status === "fulfilled") setSignal(s.value.data);
      if (h.status === "fulfilled") setHistory(h.value.data);
    });
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const activeCams = live.filter(c => c.status === "ONLINE").length;
  const totalVehicles = live.reduce((s, c) => s + (c.vehicle_count || 0), 0);
  const avgSpeed = live.length ? (live.reduce((s, c) => s + (c.avg_speed || 0), 0) / live.length).toFixed(1) : 0;
  const unack = alerts.filter(a => !a.acknowledged_by).length;
  const dist = vehicles?.distribution || {};
  const pieData = Object.entries(dist).map(([k, v]) => ({ name: k, value: v as number }));
  const PIE_COLORS = ["#22d3ee", "#7c3aed", "#3b82f6", "#22c55e", "#eab308"];

  return (
    <Shell>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <KpiCard title="Active Cameras" value={activeCams} icon={<Camera size={18} className="text-cyan-400" />} />
        <KpiCard title="Vehicles Detected" value={totalVehicles} color="purple" icon={<Car size={18} className="text-purple-400" />} />
        <KpiCard title="Avg Speed (Est.)" value={avgSpeed} unit="km/h" color="green" icon={<Gauge size={18} className="text-green-400" />} />
        <KpiCard title="Active Alerts" value={unack} color={unack > 0 ? "red" : "cyan"} icon={<AlertTriangle size={18} className="text-red-400" />} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <section className="glass p-4 lg:col-span-2">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3">Traffic Volume — Last 7 Days</h2>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={history.slice(-100)}>
              <XAxis dataKey="timestamp" tick={{ fontSize: 10, fill: "#64748b" }} tickFormatter={(t: string) => t?.slice(5, 16)} />
              <YAxis tick={{ fontSize: 10, fill: "#64748b" }} />
              <Tooltip contentStyle={{ background: "#101a3d", border: "1px solid #22d3ee44", borderRadius: 8 }} />
              <Line type="monotone" dataKey="vehicle_count" stroke="#22d3ee" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="avg_speed" stroke="#7c3aed" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </section>

        <section className="glass p-4">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3">Vehicle Distribution</h2>
          {pieData.length ? (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85}>
                  {pieData.map((_, i) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
                </Pie>
                <Legend wrapperStyle={{ fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          ) : <p className="text-xs text-slate-500 py-20 text-center">No detection data yet — start a camera analysis.</p>}
        </section>

        <section className="glass p-4 lg:col-span-2">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3">Camera Grid</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {live.map(c => (
              <div key={c.id} className="border border-white/10 rounded-xl p-3 bg-black/30">
                <div className="flex justify-between items-center text-xs">
                  <span className="font-semibold">{c.name}</span>
                  <span className="flex items-center gap-1"
                    style={{ color: CONGESTION_COLORS[c.congestion] || "#64748b" }}>
                    <span className="live-dot" style={{ background: c.status === "ONLINE" ? CONGESTION_COLORS[c.congestion] : "#334155" }} />
                    {c.status} · {c.congestion}
                  </span>
                </div>
                <div className="mt-2 flex gap-4 text-xs text-slate-400">
                  <span>Vehicles: {c.vehicle_count}</span>
                  <span>Est. Speed: {c.avg_speed?.toFixed?.(1)} km/h</span>
                </div>
              </div>
            ))}
            {!live.length && <p className="text-xs text-slate-500">No cameras configured. Add cameras in Admin Panel.</p>}
          </div>
        </section>

        <section className="glass p-4">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3">Live Alerts</h2>
          <div className="space-y-2 max-h-64 overflow-auto">
            {alerts.slice(0, 15).map(a => (
              <div key={a.id} className={`rounded-lg p-2 text-xs border ${
                a.severity === "CRITICAL" ? "border-red-500/50 bg-red-500/10" :
                a.severity === "HIGH" ? "border-amber-500/50 bg-amber-500/10" : "border-white/10 bg-white/5"}`}>
                <div className="flex justify-between">
                  <span className="font-semibold">{a.alert_type.replace("_", " ")}</span>
                  <span className="text-slate-500">{new Date(a.timestamp).toLocaleTimeString()}</span>
                </div>
                <p className="text-slate-400 mt-1">{a.message}</p>
                {a.acknowledged_by && <span className="text-green-400">✓ {a.acknowledged_by}</span>}
              </div>
            ))}
            {!alerts.length && <p className="text-xs text-slate-500">No alerts.</p>}
          </div>
        </section>

        <section className="glass p-4">
          <h2 className="text-sm font-semibold text-cyan-300 mb-2">ML Congestion Prediction</h2>
          {prediction ? (
            <div className="text-sm space-y-1">
              <div className="text-2xl font-bold" style={{ color: CONGESTION_COLORS[prediction.predicted_congestion] }}>
                {prediction.predicted_congestion}
              </div>
              <p className="text-xs text-slate-400">Confidence: {(prediction.probability * 100).toFixed(1)}%</p>
              <p className="text-xs text-slate-500">Model: {prediction.model_version}</p>
              {prediction.is_demo && (
                <p className="text-[11px] text-amber-400 border border-amber-500/30 bg-amber-500/10 rounded p-1.5">
                  ⚠ DEMO: trained on synthetic data — not real-world results
                </p>
              )}
            </div>
          ) : <p className="text-xs text-slate-500">Loading…</p>}
        </section>

        <section className="glass p-4">
          <h2 className="text-sm font-semibold text-cyan-300 mb-1">Signal Recommendation</h2>
          <p className="text-[10px] text-amber-400 mb-2 uppercase">AI Recommendation — Human Approval Required</p>
          {signal ? (
            <div className="text-sm space-y-1">
              <p className="font-semibold text-purple-300">{signal.recommended_action}</p>
              <p className="text-xs text-slate-400">{signal.reason}</p>
              <p className="text-xs text-slate-500">Priority: {signal.priority_direction} · Green: {signal.green_time}s</p>
            </div>
          ) : <p className="text-xs text-slate-500">Loading…</p>}
        </section>

        <section className="glass p-4 lg:col-span-3" style={{ height: 380 }}>
          <h2 className="text-sm font-semibold text-cyan-300 mb-2">Traffic Map</h2>
          <TrafficMap cameras={live} />
        </section>
      </div>
    </Shell>
  );
}
