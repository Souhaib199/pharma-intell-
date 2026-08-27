import { apiRequest } from "./client";
import type { ApiPage, AuditEvent, DosageForm, Manufacturer, ManufacturerStatus, Product, ProductCategory, ProductStatus, ProductSupplier, Permission, Pharmacy, PharmacyStatus, Role, StorageClass, Supplier, SupplierStatus, Tenant, User } from "../types/api";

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

export type PharmacyInput = {
  legal_name: string;
  trade_name?: string | null;
  customer_code?: string;
  country_code?: string;
  region_code?: string | null;
  region_name?: string | null;
  locality?: string | null;
  postal_address?: string | null;
  latitude?: string | null;
  longitude?: string | null;
  business_phone?: string | null;
  business_email?: string | null;
};

export const getPharmacies = (
  page = 1,
  pageSize = 25,
  filters: { search?: string; status?: PharmacyStatus | ""; region?: string; locality?: string } = {},
) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Pharmacy>>(`/api/v1/pharmacies?${params}`);
};
export const createPharmacy = (data: PharmacyInput) => apiRequest<Pharmacy>("/api/v1/pharmacies", json("POST", data));
export const getPharmacy = (pharmacyId: string) => apiRequest<Pharmacy>(`/api/v1/pharmacies/${pharmacyId}`);
export const updatePharmacy = (pharmacyId: string, data: Omit<PharmacyInput, "customer_code"> & { status?: PharmacyStatus }) => apiRequest<Pharmacy>(`/api/v1/pharmacies/${pharmacyId}`, json("PATCH", data));

export type ManufacturerInput = { name: string; country_code?: string };
export type SupplierInput = { supplier_code?: string; legal_name: string; display_name?: string | null; country_code?: string; business_phone?: string | null; business_email?: string | null; address?: string | null };
export type ProductInput = { product_code?: string; commercial_name: string; generic_name?: string | null; category?: ProductCategory; strength?: string | null; dosage_form?: DosageForm | null; presentation?: string | null; manufacturer_id?: string | null; country_of_manufacture?: string | null; barcode_gtin?: string | null; registration_reference?: string | null; storage_class?: StorageClass; status?: ProductStatus };

export const getManufacturers = (page = 1, pageSize = 100, search = "", status: ManufacturerStatus | "" = "") => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (search.trim()) params.set("search", search.trim());
  if (status) params.set("status", status);
  return apiRequest<ApiPage<Manufacturer>>(`/api/v1/manufacturers?${params}`);
};
export const createManufacturer = (data: ManufacturerInput) => apiRequest<Manufacturer>("/api/v1/manufacturers", json("POST", data));
export const updateManufacturer = (manufacturerId: string, data: Partial<ManufacturerInput> & { status?: ManufacturerStatus }) => apiRequest<Manufacturer>(`/api/v1/manufacturers/${manufacturerId}`, json("PATCH", data));

export const getProducts = (page = 1, pageSize = 25, filters: { search?: string; status?: ProductStatus | ""; category?: ProductCategory | ""; manufacturer_id?: string; dosage_form?: DosageForm | ""; storage_class?: StorageClass | ""; supplier_id?: string } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Product>>(`/api/v1/products?${params}`);
};
export const createProduct = (data: ProductInput) => apiRequest<Product>("/api/v1/products", json("POST", data));
export const getProduct = (productId: string) => apiRequest<Product>(`/api/v1/products/${productId}`);
export const updateProduct = (productId: string, data: Omit<ProductInput, "product_code">) => apiRequest<Product>(`/api/v1/products/${productId}`, json("PATCH", data));
export const getProductSuppliers = (productId: string) => apiRequest<ProductSupplier[]>(`/api/v1/products/${productId}/suppliers`);
export const assignProductSupplier = (productId: string, supplierId: string, data: { supplier_product_code?: string | null; is_preferred?: boolean }) => apiRequest<ProductSupplier>(`/api/v1/products/${productId}/suppliers/${supplierId}`, json("POST", data));
export const removeProductSupplier = (productId: string, supplierId: string) => apiRequest<void>(`/api/v1/products/${productId}/suppliers/${supplierId}`, { method: "DELETE" });

export const getSuppliers = (page = 1, pageSize = 25, filters: { search?: string; status?: SupplierStatus | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Supplier>>(`/api/v1/suppliers?${params}`);
};
export const createSupplier = (data: SupplierInput) => apiRequest<Supplier>("/api/v1/suppliers", json("POST", data));
export const getSupplier = (supplierId: string) => apiRequest<Supplier>(`/api/v1/suppliers/${supplierId}`);
export const updateSupplier = (supplierId: string, data: Omit<SupplierInput, "supplier_code"> & { status?: SupplierStatus }) => apiRequest<Supplier>(`/api/v1/suppliers/${supplierId}`, json("PATCH", data));
export const getSupplierProducts = (supplierId: string) => apiRequest<Product[]>(`/api/v1/suppliers/${supplierId}/products`);
