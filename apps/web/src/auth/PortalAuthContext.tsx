import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiClientError } from "../api/client";
import { portalLogin, portalLogout, portalMe } from "../api/portal";
import type { PortalMe } from "../types/api";

type PortalStatus = "loading" | "authenticated" | "unauthenticated" | "error";
type PortalAuthValue = { status: PortalStatus; user: PortalMe | null; error: ApiClientError | null; login: (email: string, password: string) => Promise<void>; logout: () => Promise<void>; refresh: () => Promise<PortalMe | null> };
const PortalAuthContext = createContext<PortalAuthValue | null>(null);

const asError = (error: unknown) => error instanceof ApiClientError ? error : new ApiClientError("The portal API is unavailable.");

export function PortalAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<PortalStatus>("loading");
  const [user, setUser] = useState<PortalMe | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);
  const refresh = useCallback(async () => {
    setStatus("loading"); setError(null);
    try { const next = await portalMe(); setUser(next); setStatus("authenticated"); return next; }
    catch (cause) { const nextError = asError(cause); setUser(null); setStatus(nextError.status === 401 ? "unauthenticated" : "error"); setError(nextError.status === 401 ? null : nextError); return null; }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { const onUnauthorized = () => { setUser(null); setStatus("unauthenticated"); }; window.addEventListener("pharma:portal-unauthorized", onUnauthorized); return () => window.removeEventListener("pharma:portal-unauthorized", onUnauthorized); }, []);
  const login = useCallback(async (email: string, password: string) => { await portalLogin(email, password); const next = await refresh(); if (!next) throw new ApiClientError("The portal session could not be established."); }, [refresh]);
  const logout = useCallback(async () => { try { await portalLogout(); } finally { setUser(null); setStatus("unauthenticated"); } }, []);
  return <PortalAuthContext.Provider value={useMemo(() => ({ status, user, error, login, logout, refresh }), [error, login, logout, refresh, status, user])}>{children}</PortalAuthContext.Provider>;
}
export function usePortalAuth() { const value = useContext(PortalAuthContext); if (!value) throw new Error("usePortalAuth must be used inside PortalAuthProvider"); return value; }
