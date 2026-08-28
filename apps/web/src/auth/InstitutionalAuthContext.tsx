import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiClientError } from "../api/client";
import { institutionalLogin, institutionalMe, type InstitutionalMe } from "../api/institutional";

type Status = "loading" | "authenticated" | "unauthenticated" | "error";
type Value = { status: Status; user: InstitutionalMe | null; error: ApiClientError | null; login: (email: string, password: string) => Promise<void>; logout: () => void; refresh: (workspaceId?: string) => Promise<InstitutionalMe | null> };
const Context = createContext<Value | null>(null);

export function InstitutionalAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<InstitutionalMe | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);
  const refresh = useCallback(async (workspaceId?: string) => { setStatus("loading"); try { const next = await institutionalMe(workspaceId); setUser(next); setStatus("authenticated"); return next; } catch (cause) { const nextError = cause instanceof ApiClientError ? cause : new ApiClientError("The institutional API is unavailable."); setUser(null); setStatus(nextError.status === 401 ? "unauthenticated" : "error"); setError(nextError.status === 401 ? null : nextError); return null; } }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  const login = useCallback(async (email: string, password: string) => { await institutionalLogin(email, password); if (!await refresh()) throw new ApiClientError("The institutional session could not be established."); }, [refresh]);
  const logout = useCallback(() => { setUser(null); setStatus("unauthenticated"); }, []);
  return <Context.Provider value={useMemo(() => ({ status, user, error, login, logout, refresh }), [status, user, error, login, logout, refresh])}>{children}</Context.Provider>;
}

export function useInstitutionalAuth() { const value = useContext(Context); if (!value) throw new Error("InstitutionalAuthProvider is required"); return value; }
