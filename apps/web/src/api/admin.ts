import { apiRequest } from "./client";
import type { ApiPage, AuditEvent, Permission, Role, Tenant, User } from "../types/api";

const pageQuery = (page: number, pageSize: number) => `page=${page}&page_size=${pageSize}`;
const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const getTenant = () => apiRequest<Tenant>("/api/v1/admin/tenant");
export const updateTenant = (data: Partial<Pick<Tenant, "legal_name" | "display_name" | "country_code" | "default_currency_code" | "default_timezone">>) => apiRequest<Tenant>("/api/v1/admin/tenant", json("PATCH", data));
export const getUsers = (page = 1, pageSize = 25, search = "", status = "") => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (search.trim()) params.set("search", search.trim());
  if (status) params.set("status", status);
  return apiRequest<ApiPage<User>>(`/api/v1/admin/users?${params}`);
};
export const createUser = (data: { email: string; first_name: string; last_name: string; password: string }) => apiRequest<User>("/api/v1/admin/users", json("POST", data));
export const updateUser = (userId: string, data: Partial<Pick<User, "email" | "first_name" | "last_name" | "status">>) => apiRequest<User>(`/api/v1/admin/users/${userId}`, json("PATCH", data));
export const getUserRoles = (userId: string) => apiRequest<Role[]>(`/api/v1/admin/users/${userId}/roles`);
export const getRoles = (page = 1, pageSize = 100) => apiRequest<ApiPage<Role>>(`/api/v1/admin/roles?${pageQuery(page, pageSize)}`);
export const createRole = (data: { name: string; key: string; description: string; permission_codes: string[] }) => apiRequest<Role>("/api/v1/admin/roles", json("POST", data));
export const updateRole = (roleId: string, data: Partial<Pick<Role, "name" | "description" | "status" | "permission_codes">>) => apiRequest<Role>(`/api/v1/admin/roles/${roleId}`, json("PATCH", data));
export const getPermissions = () => apiRequest<Permission[]>("/api/v1/admin/permissions");
export const assignRole = (userId: string, roleId: string) => apiRequest<{ status: string }>(`/api/v1/admin/users/${userId}/roles/${roleId}`, { method: "POST" });
export const removeRole = (userId: string, roleId: string) => apiRequest<{ status: string }>(`/api/v1/admin/users/${userId}/roles/${roleId}`, { method: "DELETE" });
export const getAuditEvents = (page = 1, pageSize = 25, filters: Record<string, string> = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<AuditEvent>>(`/api/v1/admin/audit-events?${params}`);
};
