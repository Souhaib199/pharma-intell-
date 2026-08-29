import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiClientError } from "../api/client";
import { marketLogin, marketLogout, marketMe, marketRegister } from "../api/marketplace";
import type { MarketMe } from "../api/marketplace";

type MarketAuthValue = { status: "loading" | "authenticated" | "unauthenticated" | "error"; user: MarketMe | null; error: ApiClientError | null; login: (email: string, password: string) => Promise<void>; register: (body: { email: string; password: string; first_name: string; last_name: string }) => Promise<void>; logout: () => Promise<void>; refresh: () => Promise<MarketMe | null> };
const MarketAuthContext = createContext<MarketAuthValue | null>(null);
const safeError = (cause: unknown) => cause instanceof ApiClientError ? cause : new ApiClientError("The marketplace API is unavailable.");

export function MarketAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<MarketAuthValue["status"]>("loading");
  const [user, setUser] = useState<MarketMe | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);
  const refresh = useCallback(async () => { setStatus("loading"); setError(null); try { const next = await marketMe(); setUser(next); setStatus("authenticated"); return next; } catch (cause) { const nextError = safeError(cause); setUser(null); setStatus(nextError.status === 401 ? "unauthenticated" : "error"); setError(nextError.status === 401 ? null : nextError); return null; } }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { const handler = () => { setUser(null); setStatus("unauthenticated"); }; window.addEventListener("pharma:market-unauthorized", handler); return () => window.removeEventListener("pharma:market-unauthorized", handler); }, []);
  const login = useCallback(async (email: string, password: string) => { await marketLogin(email, password); if (!await refresh()) throw new ApiClientError("The marketplace session could not be established."); }, [refresh]);
  const register = useCallback(async (body: { email: string; password: string; first_name: string; last_name: string }) => { await marketRegister(body); if (!await refresh()) throw new ApiClientError("The marketplace session could not be established."); }, [refresh]);
  const logout = useCallback(async () => { try { await marketLogout(); } finally { setUser(null); setStatus("unauthenticated"); } }, []);
  return <MarketAuthContext.Provider value={useMemo(() => ({ status, user, error, login, register, logout, refresh }), [error, login, logout, refresh, register, status, user])}>{children}</MarketAuthContext.Provider>;
}
export function useMarketAuth() { const value = useContext(MarketAuthContext); if (!value) throw new Error("useMarketAuth must be used inside MarketAuthProvider"); return value; }
