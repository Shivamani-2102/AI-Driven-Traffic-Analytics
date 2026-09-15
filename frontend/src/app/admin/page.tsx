"use client";
import { useEffect, useState } from "react";
import api from "@/lib/api";
import Shell from "@/components/Shell";
import { UserPlus, Trash2, ShieldAlert } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";

export default function Admin() {
  const { can, user } = useAuth();
  const [users, setUsers] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [tab, setTab] = useState<"users" | "logs">("users");
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "OPERATOR" });
  const [msg, setMsg] = useState("");

  const load = () => {
    if (!can("manageUsers")) return;
    api.get("/api/users").then(r => setUsers(r.data)).catch(() => {});
    api.get("/api/logs").then(r => setLogs(r.data)).catch(() => {});
  };
  useEffect(() => { load(); }, []);

  if (!can("manageUsers")) return <Shell>
    <div className="glass p-8 text-center text-slate-400">Access denied — ADMIN role required.</div></Shell>;

  const create = async () => {
    setMsg("");
    try { await api.post("/api/users", form); setMsg("User created."); setForm({ name: "", email: "", password: "", role: "OPERATOR" }); load(); }
    catch (e: any) { setMsg(e.response?.data?.detail || "Failed."); }
  };
  const del = async (id: number) => { if (confirm("Delete this user?")) { await api.delete(`/api/users/${id}`); load(); } };
  const role = async (id: number, r: string) => { await api.put(`/api/users/id/role?role={id}/role?role=id/role?role={r}`, {}); load(); };

  return (
    <Shell>
      <div className="flex gap-2 mb-4">
        {(["users", "logs"] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-1.5 rounded-lg text-sm ${tab === t ? "bg-cyan-500/20 text-cyan-300" : "text-slate-400"}`}>
            {t === "users" ? "User Management" : "System Audit Log"}
          </button>
        ))}
      </div>
      {tab === "users" ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <section className="glass p-4 space-y-2 text-sm">
            <h2 className="font-semibold text-cyan-300 flex items-center gap-2"><UserPlus size={15} /> Create User</h2>
            {["name", "email", "password"].map(f => (
              <input key={f} placeholder={f} type={f === "password" ? "password" : "text"} value={(form as any)[f]}
                onChange={e => setForm({ ...form, [f]: e.target.value })}
                className="w-full glass bg-transparent p-2 text-sm rounded-lg" />
            ))}
            <select value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}
              className="w-full glass bg-transparent p-2 text-sm rounded-lg">
              {["ADMIN", "OPERATOR", "ANALYST", "VIEWER"].map(r => <option key={r}>{r}</option>)}
            </select>
            <button onClick={create} className="w-full py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-semibold">Create</button>
            {msg && <p className="text-xs text-amber-400">{msg}</p>}
          </section>
          <section className="glass p-4 lg:col-span-2 overflow-auto">
            <h2 className="text-sm font-semibold text-cyan-300 mb-3">Users</h2>
            <table className="w-full text-xs">
              <thead><tr className="text-slate-500 text-left"><th className="p-2">Name</th><th>Email</th><th>Role</th><th></th></tr></thead>
              <tbody>
                {users.map(u => (
                  <tr key={u.id} className="border-t border-white/10">
                    <td className="p-2">{u.name}</td>
                    <td className="text-slate-400">{u.email}</td>
                    <td>
                      <select value={u.role} disabled={u.email === user?.email}
                        onChange={e => role(u.id, e.target.value)}
                        className="bg-transparent border border-white/10 rounded px-1 py-0.5">
                        {["ADMIN", "OPERATOR", "ANALYST", "VIEWER"].map(r => <option key={r} className="bg-[#101a3d]">{r}</option>)}
                      </select>
                    </td>
                    <td>
                      {u.email !== user?.email &&
                        <button onClick={() => del(u.id)} className="text-red-400 hover:text-red-300"><Trash2 size={14} /></button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      ) : (
        <section className="glass p-4">
          <h2 className="text-sm font-semibold text-cyan-300 mb-3 flex items-center gap-2"><ShieldAlert size={15} /> Audit Trail (most recent 200)</h2>
          <div className="max-h-[500px] overflow-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-[#101a3d]"><tr className="text-slate-500 text-left"><th className="p-2">Time</th><th>User</th><th>Action</th><th>Detail</th></tr></thead>
              <tbody>
                {logs.map(l => (
                  <tr key={l.id} className="border-t border-white/10">
                    <td className="p-2 text-slate-500">{new Date(l.timestamp).toLocaleString()}</td>
                    <td>{l.user_email}</td>
                    <td className="text-cyan-400">{l.action}</td>
                    <td className="text-slate-400">{l.detail || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </Shell>
  );
}
