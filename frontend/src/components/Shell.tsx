"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { Activity, Video, BarChart3, FileText, Settings, FlaskConical, LogOut, Bell } from "lucide-react";
import { useState } from "react";

const NAV = [
  { href: "/dashboard",   label: "Dashboard",   icon: Activity,    perm: null },
  { href: "/cameras",     label: "CCTV Cameras", icon: Video,      perm: null },
  { href: "/analytics",   label: "Analytics",    icon: BarChart3,  perm: null },
  { href: "/reports",     label: "Reports",      icon: FileText,   perm: "reports" },
  { href: "/experiments", label: "Experiments",  icon: FlaskConical, perm: "experiments" },
  { href: "/admin",       label: "Admin Panel",  icon: Settings,   perm: "manageUsers" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  if (!user) return <>{children}</>;

  return (
    <div className="min-h-screen flex flex-col">
      <header className="glass !rounded-none border-b border-white/10 px-4 py-3 flex items-center gap-4 sticky top-0 z-50">
        <div className="flex items-center gap-2 font-bold text-cyan-400">
          <Activity className="text-cyan-400" /> AI TRAFFIC ANALYTICS
        </div>
        <span className="hidden md:flex items-center gap-1 text-xs text-green-400">
          <span className="live-dot" /> LIVE
        </span>
        <nav className="hidden md:flex gap-1 ml-4">
          {NAV.filter(n => !n.perm || user).map(n => (
            <Link key={n.href} href={n.href}
              className={`px-3 py-1.5 rounded-lg text-sm ${path === n.href ? "bg-cyan-500/20 text-cyan-300" : "text-slate-400 hover:text-white"}`}>
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <Bell className="text-slate-400" size={18} />
          <div className="text-right hidden sm:block">
            <div className="font-medium">{user.name}</div>
            <div className="text-xs text-cyan-400">{user.role}</div>
          </div>
          <button onClick={logout} className="text-slate-400 hover:text-red-400" aria-label="Logout">
            <LogOut size={18} />
          </button>
          <button className="md:hidden" onClick={() => setOpen(!open)} aria-label="Menu">☰</button>
        </div>
      </header>
      {open && (
        <nav className="md:hidden glass m-2 p-2 flex flex-col gap-1">
          {NAV.map(n => (
            <Link key={n.href} href={n.href} onClick={() => setOpen(false)} className="px-3 py-2 rounded-lg text-sm">
              {n.label}
            </Link>
          ))}
        </nav>
      )}
      <main className="flex-1 p-4 md:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      <footer className="text-center text-xs text-slate-500 py-3">
        AI-Driven Traffic Analytics · YOLOv8 · Neon PostgreSQL · Signal outputs are recommendations, human approval required
      </footer>
    </div>
  );
}
