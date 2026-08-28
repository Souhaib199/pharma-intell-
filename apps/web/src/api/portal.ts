import { apiRequest } from "./client";
import type { PortalCatalogPage, PortalDelivery, PortalInvoice, PortalMe, PortalNotificationPage, PortalOrder, PortalOrderPage, PortalRole } from "../types/api";

const query = (page: number, pageSize: number) => `page=${page}&page_size=${pageSize}`;

export const portalLogin = (email: string, password: string) => apiRequest<PortalMe>("/api/v1/portal/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
export const portalActivate = (token: string, password: string) => apiRequest<PortalMe>("/api/v1/portal/activate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token, password }) });
export const portalMe = () => apiRequest<PortalMe>("/api/v1/portal/me");
export const portalLogout = () => apiRequest<void>("/api/v1/portal/logout", { method: "POST" });
export const getPortalCatalog = (page = 1, pageSize = 24, search = "") => apiRequest<PortalCatalogPage>(`/api/v1/portal/catalog?${query(page, pageSize)}${search.trim() ? `&search=${encodeURIComponent(search.trim())}` : ""}`);
export const createPortalOrder = (items: { product_id: string; quantity: number }[], customer_reference: string | null, idempotencyKey: string) => apiRequest<PortalOrder>("/api/v1/portal/orders", { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ items, customer_reference }) });
export const getPortalOrders = (page = 1, pageSize = 20) => apiRequest<PortalOrderPage>(`/api/v1/portal/orders?${query(page, pageSize)}`);
export const getPortalOrder = (id: string) => apiRequest<PortalOrder>(`/api/v1/portal/orders/${id}`);
export const getPortalDeliveries = (page = 1, pageSize = 20) => apiRequest<{ items: PortalDelivery[]; page: number; page_size: number; total: number }>(`/api/v1/portal/deliveries?${query(page, pageSize)}`);
export const getPortalInvoices = (page = 1, pageSize = 20) => apiRequest<{ items: PortalInvoice[]; page: number; page_size: number; total: number }>(`/api/v1/portal/invoices?${query(page, pageSize)}`);
export const getPortalNotifications = (page = 1, pageSize = 20) => apiRequest<PortalNotificationPage>(`/api/v1/portal/notifications?${query(page, pageSize)}`);
export const readPortalNotification = (id: string) => apiRequest<{ unread_count: number }>(`/api/v1/portal/notifications/${id}/read`, { method: "POST" });
export type PortalInvitation = { id: string; email: string; role: PortalRole; expires_at: string; accepted_at: string | null; revoked_at: string | null; created_at: string; invitation_url: string | null };
export type PortalMember = { portal_user_id: string; email: string; role: PortalRole; status: "active" | "disabled"; activated_at: string | null; disabled_at: string | null };
export type PortalAccess = { invitations: PortalInvitation[]; members: PortalMember[] };
export const getPortalAccess = (pharmacyId: string) => apiRequest<PortalAccess>(`/api/v1/pharmacies/${pharmacyId}/portal-access`);
export const createPortalInvitation = (pharmacyId: string, email: string, role: PortalRole) => apiRequest<PortalInvitation>(`/api/v1/pharmacies/${pharmacyId}/portal-access/invitations`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, role }) });
export const revokePortalInvitation = (pharmacyId: string, invitationId: string) => apiRequest<void>(`/api/v1/pharmacies/${pharmacyId}/portal-access/invitations/${invitationId}/revoke`, { method: "POST" });
export const setPortalMemberStatus = (pharmacyId: string, userId: string, status: "activate" | "disable") => apiRequest<void>(`/api/v1/pharmacies/${pharmacyId}/portal-access/members/${userId}/${status}`, { method: "POST" });
