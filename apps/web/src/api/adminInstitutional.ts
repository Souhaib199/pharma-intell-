import { apiRequest } from "./client";

export type CommercialWorkspace = { workspace_id: string; workspace_type: string; display_name: string; account_code: string | null; account_status: string | null; payment_terms_days: number | null; credit_limit: string | null; credit_hold: boolean | null; outstanding: string };
export type CommercialOrder = { order_id: string; order_number: string; workspace_id: string; workspace_type: string; customer_name: string; procurement_request_id: string; status: string; currency_code: string; grand_total: string; created_at: string };
export type CommercialAnalytics = { orders_by_customer_type: Record<string, number>; confirmed_value_by_customer_type: Record<string, string>; fulfilled_value: string; issued_invoices: string; payments: string; outstanding: string; returns: number; returned_quantity: number; restocked_quantity: number; rejected_returns: number; receiving_discrepancies: number };

const json = (method: string, body: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const base = "/api/v1/admin/institutional-commercial";

export function getCommercialWorkspaces() { return apiRequest<CommercialWorkspace[]>(`${base}/workspaces`); }
export function updateCommercialAccount(workspaceId: string, data: { account_code: string; payment_terms_days: number; credit_limit: string | null; credit_hold: boolean; delivery_instructions?: string; notes?: string }) { return apiRequest<CommercialWorkspace>(`${base}/workspaces/${workspaceId}/account`, json("PUT", data)); }
export function getCommercialOrders(page = 1, pageSize = 25, filters: { customer_type?: string; status?: string } = {}) { const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) }); Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); }); return apiRequest<{ items: CommercialOrder[]; page: number; page_size: number; total: number }>(`${base}/orders?${params}`); }
export function createCommercialPriceList(data: { name: string; currency_code: string }) { return apiRequest<{ id: string; name: string; currency_code: string; active: boolean }>(`${base}/price-lists`, json("POST", data)); }
export function assignCommercialPriceList(workspaceId: string, data: { price_list_id: string; valid_from: string; valid_until?: string | null }) { return apiRequest<{ id: string; workspace_id: string; price_list_id: string }>(`${base}/workspaces/${workspaceId}/price-list-assignments`, json("POST", data)); }
export function addCustomerPrice(workspaceId: string, data: { product_id: string; unit_price: string; valid_from: string; valid_until?: string | null; contract_reference?: string | null }) { return apiRequest<{ id: string; workspace_id: string; product_id: string; unit_price: string }>(`${base}/workspaces/${workspaceId}/customer-prices`, json("POST", data)); }
export function getCommercialAnalytics() { return apiRequest<CommercialAnalytics>(`${base}/analytics`); }
export type CommercialCreditNote = { id: string; credit_note_number: string; workspace_id: string; invoice_id: string; return_id: string; status: string; currency_code: string; subtotal: string; total: string; reason: string; issue_date: string | null };
export function getCommercialCreditNotes() { return apiRequest<CommercialCreditNote[]>(`${base}/credit-notes`); }
export function createCommercialCreditNote(returnId: string, reason: string) { return apiRequest<CommercialCreditNote>(`${base}/returns/${returnId}/credit-note?reason=${encodeURIComponent(reason)}`, json("POST", undefined)); }
export function issueCommercialCreditNote(noteId: string) { return apiRequest<CommercialCreditNote>(`${base}/credit-notes/${noteId}/issue`, json("POST", undefined)); }
export function voidCommercialCreditNote(noteId: string, reason: string) { return apiRequest<CommercialCreditNote>(`${base}/credit-notes/${noteId}/void`, json("POST", { reason })); }
export function confirmCommercialOrder(orderId: string) { return apiRequest<{ id: string; status: string }>(`${base}/orders/${orderId}/confirm`, json("POST", undefined)); }
export function cancelCommercialOrder(orderId: string) { return apiRequest<{ id: string; status: string }>(`${base}/orders/${orderId}/cancel`, json("POST", undefined)); }
