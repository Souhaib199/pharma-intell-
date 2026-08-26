import { apiRequest } from "./client";
import type { SessionUser } from "../types/api";

export const getCurrentUser = () => apiRequest<SessionUser>("/api/v1/auth/me");

export const login = (email: string, password: string) => apiRequest<SessionUser>("/api/v1/auth/login", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email, password }),
});

export const logout = () => apiRequest<{ status: string }>("/api/v1/auth/logout", { method: "POST" });
