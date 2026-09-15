"use client";
import { useEffect, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, Legend, CartesianGrid } from "recharts";

export default function Analytics() {
  const [violations, setViolations] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [days, setDays] = useState(7);

  useEffect(() => {
    api.get(`/api/traffic/history?days=${days}`).then(r => setHistory(r.data));
    api.get("/api/violations").then(r => setViolations(r.data));
  }, [days]);

  const vData = Object.entries(violations?.by_type || {}).map(([k, v]) => ({ type: k, count: v as number }));
  const congestionFreq = ["LOW", "MODERATE", "HIGH", "CRITICAL"].map(l => ({
    level: l, count: history.filter(h => h.congestion === l).length }));

  return (
    <Shell>
      <div className="flex items-center gap-3 mb-4">
        <h1 className="text-lg font-bold">Historical Analytics</h1>
        <select value={days} onChange={e => setDays(+e.target.value)}
          className="glass text-sm px-3 py-1.5 rounded-lg bg-transparent">
          <option value={1}>Last 24h</option><option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
        </select>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="glass p-4">
          <h2 className="text-sm text-cyan-300 mb-2">Traffic Volume Over Time</h2>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={history.slice(-200)}>
              <CartesianGrid stroke="#1e293b" /><XAxis dataKey="timestamp" tick={{ fontSize: 9, fill: "#64748b" }} tickFormatter={(t: string) => t?.slice(5, 16)} />
              <YAxis tick={{ fontSize: 10, fill: "#64748b" }} /><Tooltip contentStyle={{ background: "#101a3d" }} />
              <Legend /><Line type="monotone" dataKey="vehicle_count" stroke="#22d3ee" dot={false} name="Vehicles" />
              <Line type="monotone" dataKey="flow_rate" stroke="#7c3aed" dot={false} name="Flow" />
            </LineChart>
          </ResponsiveContainer>
        </section>
        <section className="glass p-4">
          <h2 className="text-sm text-cyan-300 mb-2">Violations by Type</h2>
          {vData.length ? <ResponsiveContainer width="100%" height={260}>
            <BarChart data={vData}><CartesianGrid stroke="#1e293b" />
              <XAxis dataKey="type" tick={{
                fontSize: 10,
                fill: "#64748b"
              }} />
              <YAxis tick={{ fontSize: 10, fill: "#64748b" }} />
              <Tooltip contentStyle={{ background: "#101a3d" }} />
              <Legend />
              <Bar dataKey="count" fill="#22d3ee" name="Violations" />
            </BarChart>
          </ResponsiveContainer> : <p className="text-sm text-muted-foreground">No violation data available.</p>}
        </section>
        <section className="glass p-4">
          <h2 className="text-sm text-cyan-300 mb-2">Congestion Frequency</h2>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={congestionFreq}>
              <CartesianGrid stroke="#1e293b" />
              <XAxis dataKey="level" tick={{ fontSize: 10, fill: "#64748b" }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: "#64748b" }} />
              <Tooltip contentStyle={{ background: "#101a3d" }} />
              <Bar dataKey="count" fill="#7c3aed" name="Measurements" />
            </BarChart>
          </ResponsiveContainer>
        </section>
      </div>
    </Shell>
  );
}