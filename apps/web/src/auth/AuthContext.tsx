import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { getCurrentUser, login as loginRequest, logout as logoutRequest } from "../api/auth";
import { ApiClientError } from "../api/client";
import type { SessionUser } from "../types/api";

type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "error";
type AuthContextValue = {
  status: AuthStatus;
  user: SessionUser | null;
  error: ApiClientError | null;
  refresh: () => Promise<SessionUser | null>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  hasPermission: (permission: string) => boolean;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function asApiError(error: unknown): ApiClientError {
  return error instanceof ApiClientError ? error : new ApiClientError("The API is unavailable.");
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<SessionUser | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);

  const refresh = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const nextUser = await getCurrentUser();
      setUser(nextUser);
      setStatus("authenticated");
      return nextUser;
    } catch (cause) {
      const nextError = asApiError(cause);
      setUser(null);
      if (nextError.status === 401) {
        setStatus("unauthenticated");
        setError(null);
      } else {
        setStatus("error");
        setError(nextError);
      }
      return null;
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    const handleUnauthorized = () => {
      setUser(null);
      setStatus("unauthenticated");
      setError(null);
    };
    window.addEventListener("pharma:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("pharma:unauthorized", handleUnauthorized);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    await loginRequest(email, password);
    const nextUser = await refresh();
    if (!nextUser) throw new ApiClientError("Your session could not be established. Please try again.");
  }, [refresh]);

  const logout = useCallback(async () => {
    try { await logoutRequest(); } finally {
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  const value = useMemo<AuthContextValue>(() => ({
    status, user, error, refresh, login, logout,
    hasPermission: (permission) => Boolean(user?.permissions.includes(permission)),
  }), [error, login, logout, refresh, status, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
