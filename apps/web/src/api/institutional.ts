import { apiRequest } from "./client";

export type InstitutionalWorkspace = { id: string; workspace_type: string; display_name: string; role: string; capabilities: string[] };
export type InstitutionalMe = { portal_user_id: string; email: string; workspace: InstitutionalWorkspace };
export type Department = { id: string; code: string; name: string; department_type: string; active: boolean };
export type InstitutionalPatient = { id: string; patient_reference: string; first_name: string; last_name: string; status: string };

export function institutionalLogin(email: string, password: string) { return apiRequest<InstitutionalMe>("/api/v1/institution/login", { method: "POST", body: JSON.stringify({ email, password }), headers: { "Content-Type": "application/json" } }); }
export function institutionalMe(workspaceId?: string) { return apiRequest<InstitutionalMe>("/api/v1/institution/me", workspaceId ? { headers: { "X-Institution-Workspace-ID": workspaceId } } : undefined); }
export function institutionalWorkspaces() { return apiRequest<InstitutionalWorkspace[]>("/api/v1/institution/workspaces"); }
export function institutionalDashboard(workspaceId: string) { return apiRequest<{ workspace_id: string; departments: number; open_episodes: number; pending_procurement: number }>("/api/v1/institution/dashboard", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }
export function institutionalDepartments(workspaceId: string) { return apiRequest<Department[]>("/api/v1/institution/departments", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }
export function institutionalPatients(workspaceId: string) { return apiRequest<InstitutionalPatient[]>("/api/v1/institution/patients", { headers: { "X-Institution-Workspace-ID": workspaceId } }); }

export type InstitutionalCatalogItem = { product_id: string; product_code: string; name: string; manufacturer: string | null; category: string; dosage_form: string | null; availability: number; customer_price: string | null; currency_code: string; price_source: string | null };
export type InstitutionalOrderLine = { id: string; product_id: string; product_code: string; product_name: string; quantity: number; unit_price: string; line_total: string };
export type InstitutionalOrder = { id: string; order_number: string; status: string; currency_code: string; subtotal: string; grand_total: string; source_procurement_request_id: string; delivery_destination_id: string | null; lines: InstitutionalOrderLine[]; created_at: string; updated_at: string };
export type InstitutionalFinance = { account: { account_code: string; status: string; payment_terms_days: number; credit_limit: string | null; credit_hold: boolean; delivery_instructions: string | null }; invoices: Array<{ id: string; invoice_number: string; order_id: string; status: string; currency_code: string; grand_total: string; amount_paid: string; outstanding: string; due_date: string }>; total_invoiced: string; total_paid: string; outstanding: string; overdue: string };

function institutionalCommercial<T>(path: string, workspaceId: string, init?: RequestInit) { return apiRequest<T>(`/api/v1/institution/commercial${path}`, { ...init, headers: { ...init?.headers, "X-Institution-Workspace-ID": workspaceId } }); }
export function institutionalCatalog(workspaceId: string, search = "") { return institutionalCommercial<{ items: InstitutionalCatalogItem[]; total: number }>(`/catalog${search ? `?search=${encodeURIComponent(search)}` : ""}`, workspaceId); }
export function institutionalOrders(workspaceId: string) { return institutionalCommercial<InstitutionalOrder[]>("/orders", workspaceId); }
export function institutionalOrder(workspaceId: string, orderId: string) { return institutionalCommercial<InstitutionalOrder>(`/orders/${orderId}`, workspaceId); }
export function institutionalFinance(workspaceId: string) { return institutionalCommercial<InstitutionalFinance>("/finance", workspaceId); }
export function institutionalNotifications(workspaceId: string) { return institutionalCommercial<{ items: Array<{ id: string; title: string; message: string; severity: string; created_at: string }>; unread_count: number }>("/notifications", workspaceId); }
