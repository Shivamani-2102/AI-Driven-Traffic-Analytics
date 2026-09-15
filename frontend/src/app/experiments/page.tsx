"use client";
import { useEffect, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import { FlaskConical, AlertTriangle } from "lucide-react";

export default function Experiments() {
  const [runs, setRuns] = useState<any[]>([]);
  const [condition, setCondition] = useState("NORMAL");
  const [result, setResult] = useState<any>(null);

  const load = () => api.get("/api/experiments").then(r => setRuns(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);

  const run = async () => {
    try {
      const { data } = await api.post("/api/experiments/run", { condition });
      setResult(data); load();
    } catch { setResult({ note: "Failed (requires ADMIN or ANALYST)." }); }
  };

  return (
    <Shell>
      <h1 className="text-lg font-bold mb-1">Experiment Log</h1>
      <p className="text-xs text-slate-500 mb-4">
        Records model evaluations with explicit dataset conditions. Synthetic-data runs are flagged <span className="text-amber-400">SYNTHETIC</span>.
      </p>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <section className="glass p-4 space-y-3">
          <h2 className="text-sm font-semibold text-cyan-300 flex items-center gap-2"><FlaskConical size={15} /> Run Evaluation</h2>
          <select value={condition} onChange={e => setCondition(e.target.value)} className="w-full glass bg-transparent p-2 text-sm rounded-lg">
            <option>NORMAL</option><option>LOW_LIGHT</option><option>RAINFALL</option><option>CROWDED</option>
          </select>
          <button onClick={run} className="w-full py-2 rounded-xl bg-gradient-to-r from-purple-500 to-cyan-500 text-white text-sm font-semibold">
            Execute
          </button>
          {result && (
            <div className="text-xs space-y-1">
              <pre className="bg-black/40 p-2 rounded-lg overflow-auto text-[10px]">{JSON.stringify(result.metrics || result, null, 2)}</pre>
              {(result.note || result.metrics?.note) && (
                <p className="text-amber-400 flex gap-1"><AlertTriangle size={12} className="shrink-0 mt-0.5" />{result.note || result.metrics?.note}</p>
              )}
            </div>
          )}
        </section>
        <section className="glass p-4 lg:col-span-2 overflow-auto">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3">Run History</h2>
          <table className="w-full text-xs">
            <thead><tr className="text-slate-500 text-left"><th className="p-2">Name</th><th>Condition</th><th>Precision</th><th>Recall</th><th>Data</th></tr></thead>
            <tbody>
              {runs.map(r => (
                <tr key={r.id} className="border-t border-white/10">
                  <td className="p-2">{r.name}</td>
                  <td>{r.condition}</td>
                  <td>{r.precision != null ? (r.precision * 100).toFixed(1) + "%" : "—"}</td>
                  <td>{r.recall != null ? (r.recall * 100).toFixed(1) + "%" : "—"}</td>
                  <td>{r.is_synthetic ? <span className="text-amber-400">SYNTHETIC</span> : <span className="text-green-400">REAL</span>}</td>
                </tr>
              ))}
              {!runs.length && <tr><td colSpan={5} className="p-4 text-slate-500 text-center">No experiment runs recorded.</td></tr>}
            </tbody>
          </table>
        </section>
      </div>
    </Shell>
  );
}
