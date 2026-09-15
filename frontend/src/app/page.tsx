"use client";
import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { Activity, Mail, Lock, AlertTriangle } from "lucide-react";

export default function Login() {
  const { login, user } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("Admin@123");
  const [remember, setRemember] = useState(true);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => { if (user) router.replace("/dashboard"); }, [user]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(""); setLoading(true);
    try {
      const d = await login(email, password, remember);
      router.replace(d.role === "VIEWER" ? "/dashboard" : "/dashboard");
    } catch (ex: any) {
      setErr(ex.response?.data?.detail || "Login failed. Check credentials.");
    } finally { setLoading(false); }
  };

  return (
    <main className="min-h-screen flex items-center justify-center relative overflow-hidden bg-navy">
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(34,211,238,0.15),transparent_60%),radial-gradient(ellipse_at_bottom_right,rgba(124,58,237,0.15),transparent_60%)]" />
      <div className="animated-border p-[2px] rounded-3xl w-[92%] max-w-md relative z-10">
        <div className="glass !bg-[#0d1533]/90 rounded-3xl p-8">
          <div className="flex items-center gap-3 mb-6 justify-center">
            <Activity className="text-cyan-400" size={36} />
            <div>
              <h1 className="text-xl font-bold text-white">AI Traffic Analytics</h1>
              <p className="text-xs text-cyan-400">Traffic Control Room Access</p>
            </div>
          </div>
          <form onSubmit={submit} className="space-y-4">
            <label className="block">
              <span className="text-xs text-slate-400">Email</span>
              <div className="flex items-center gap-2 glass px-3 mt-1">
                <Mail size={16} className="text-slate-500" />
                <input className="bg-transparent py-2.5 w-full outline-none text-sm" value={email}
                  onChange={e => setEmail(e.target.value)} type="email" required autoComplete="username" />
              </div>
            </label>
            <label className="block">
              <span className="text-xs text-slate-400">Password</span>
              <div className="flex items-center gap-2 glass px-3 mt-1">
                <Lock size={16} className="text-slate-500" />
                <input className="bg-transparent py-2.5 w-full outline-none text-sm" value={password}
                  onChange={e => setPassword(e.target.value)} type="password" required autoComplete="current-password" />
              </div>
            </label>
            <div className="flex justify-between items-center text-xs">
              <label className="flex items-center gap-2 text-slate-400">
                <input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} /> Remember me
              </label>
              <button type="button" className="text-cyan-400 hover:underline">Forgot password?</button>
            </div>
            {err && (
              <div className="flex items-center gap-2 text-red-400 text-xs bg-red-500/10 border border-red-500/30 rounded-lg p-2.5">
                <AlertTriangle size={14} /> {err}
              </div>
            )}
            <button disabled={loading}
              className="w-full py-2.5 rounded-xl font-semibold bg-gradient-to-r from-cyan-500 to-blue-600 text-white hover:opacity-90 disabled:opacity-50">
              {loading ? "Authenticating…" : "Sign In"}
            </button>
          </form>
          <p className="text-[11px] text-slate-500 mt-5 text-center">
            Demo accounts: admin@example.com / Admin@123 · operator@example.com / Operator@123<br/>
            analyst@example.com / Analyst@123 · viewer@example.com / Viewer@123
          </p>
        </div>
      </div>
    </main>
  );
}
