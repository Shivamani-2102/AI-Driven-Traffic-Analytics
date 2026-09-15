"use client";
import { createContext, useContext, useState, useEffect, ReactNode } from "react";
import api from "@/lib/api";

type Role = "ADMIN" | "OPERATOR" | "ANALYST" | "VIEWER";
const AuthCtx = createContext<any>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const t = localStorage.getItem("token");
    if (t) api.get("/api/auth/me").then(r => setUser(r.data)).catch(() => localStorage.clear())
      .finally(() => setLoading(false));
    else setLoading(false);
  }, []);

  const login = async (email: string, password: string, remember: boolean) => {
    const fd = new URLSearchParams({ username: email, password });
    const { data } = await api.post(`/api/auth/login?remember=${remember}`, fd);
    localStorage.setItem("token", data.access_token);
    localStorage.setItem("refresh", data.refresh_token);
    setUser({ email, name: data.name, role: data.role });
    return data;
  };

  const logout = () => { localStorage.clear(); setUser(null); };
  const can = (perm: string) => {
    const m: Record<string, Role[]> = {
      manageUsers: ["ADMIN"], manageCameras: ["ADMIN", "OPERATOR"],
      reports: ["ADMIN", "ANALYST"], experiments: ["ADMIN", "ANALYST"],
      acknowledge: ["ADMIN", "OPERATOR"],
    };
    return user && m[perm]?.includes(user.role);
  };
  return <AuthCtx.Provider value={{ user, login, logout, can, loading }}>{children}</AuthCtx.Provider>;
}
export const useAuth = () => useContext(AuthCtx);
