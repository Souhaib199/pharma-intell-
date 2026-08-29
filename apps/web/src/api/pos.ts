import { apiRequest } from "./client";

export type POSProduct = { id: string; name: string; barcode_gtin: string | null; dosage_form: string | null; pack_size: string | null; stock_unit: string; retail_price: string | number; available_quantity: number; near_expiry: boolean };
export type RetailSaleLine = { id: string; product_id: string; product_name: string; barcode: string | null; quantity: number; unit_price: string | number; discount: string | number; line_total: string | number; cost_available: boolean };
export type RetailSale = { id: string; sale_number: string; source: string; status: string; subtotal: string | number; discount_total: string | number; total: string | number; payment_status: string; created_at: string; completed_at: string | null; voided_at: string | null; void_reason: string | null; lines: RetailSaleLine[]; payment: { method: string; amount: string | number } | null };
export type POSSummary = { business_date: string; sales_count: number; gross_sales: string | number; discounts: string | number; voids: string | number; cash_expected: string | number; card_recorded: string | number };
export type RetailClosing = POSSummary & { id: string; actual_cash: string | number | null; variance: string | number | null; closed_at: string };

export const searchPOSProducts = (q = "") => apiRequest<POSProduct[]>(`/api/v1/portal/pos/search${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`);
export const createRetailSale = (lines: { product_id: string; quantity: number; discount?: number }[], payment_method: string, idempotencyKey: string) => apiRequest<RetailSale>("/api/v1/portal/pos/sales", { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ lines, payment_method }) });
export const getRetailSales = () => apiRequest<RetailSale[]>("/api/v1/portal/pos/sales");
export const getRetailSale = (id: string) => apiRequest<RetailSale>(`/api/v1/portal/pos/sales/${id}`);
export const voidRetailSale = (id: string, reason: string) => apiRequest<RetailSale>(`/api/v1/portal/pos/sales/${id}/void?reason=${encodeURIComponent(reason)}`, { method: "POST" });
export const getPOSSummary = (date?: string) => apiRequest<POSSummary>(`/api/v1/portal/pos/summary${date ? `?business_date=${date}` : ""}`);
export const getClosingPreview = (date: string) => apiRequest<POSSummary>(`/api/v1/portal/pos/closing-preview?business_date=${date}`);
export const closePOSDay = (business_date: string, actual_cash: number | null) => apiRequest<RetailClosing>("/api/v1/portal/pos/closing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ business_date, actual_cash }) });
export const updateRetailPrice = (productId: string, retail_price: number) => apiRequest<{ product_id: string; retail_price: string }>(`/api/v1/portal/pos/products/${productId}/price`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ retail_price }) });
