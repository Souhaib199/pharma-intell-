import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiClientError } from "../api/client";
import { professionalLogin, professionalLogout, professionalMe } from "../api/professional";
import type { ProfessionalMe } from "../types/professional";

type Status = "loading" | "authenticated" | "unauthenticated" | "error";
type ProfessionalAuthValue = { status: Status; user: ProfessionalMe | null; error: ApiClientError | null; login: (email: string, password: string) => Promise<void>; logout: () => Promise<void>; refresh: (workspaceId?: string) => Promise<ProfessionalMe | null>; selectWorkspace: (workspaceId: string) => Promise<void> };
const Context = createContext<ProfessionalAuthValue | null>(null);

export function ProfessionalAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<ProfessionalMe | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);
  const refresh = useCallback(async (workspaceId?: string) => {
    setStatus("loading"); setError(null);
    try { const next = await professionalMe(workspaceId); setUser(next); setStatus("authenticated"); return next; }
    catch (cause) { const nextError = cause instanceof ApiClientError ? cause : new ApiClientError("The professional API is unavailable."); setUser(null); setStatus(nextError.status === 401 ? "unauthenticated" : "error"); setError(nextError.status === 401 ? null : nextError); return null; }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { const onUnauthorized = () => { setUser(null); setStatus("unauthenticated"); }; window.addEventListener("pharma:professional-unauthorized", onUnauthorized); return () => window.removeEventListener("pharma:professional-unauthorized", onUnauthorized); }, []);
  const login = useCallback(async (email: string, password: string) => { await professionalLogin(email, password); const next = await refresh(); if (!next) throw new ApiClientError("The professional session could not be established."); }, [refresh]);
  const logout = useCallback(async () => { try { await professionalLogout(); } finally { setUser(null); setStatus("unauthenticated"); } }, []);
  const selectWorkspace = useCallback(async (workspaceId: string) => { const next = await refresh(workspaceId); if (!next) throw new ApiClientError("The workspace could not be selected."); window.dispatchEvent(new Event("pharma:professional-workspace-changed")); }, [refresh]);
  return <Context.Provider value={useMemo(() => ({ status, user, error, login, logout, refresh, selectWorkspace }), [error, login, logout, refresh, selectWorkspace, status, user])}>{children}</Context.Provider>;
}
export function useProfessionalAuth() { const value = useContext(Context); if (!value) throw new Error("useProfessionalAuth must be used inside ProfessionalAuthProvider"); return value; }
