import { apiRequest } from "./client";
import type { ApiPage, AuditEvent, Availability, Batch, BatchQualityStatus, BatchStatus, CreditContactAttempt, CreditControlSummary, CreditGracePeriod, CreditHold, CreditReceivable, CustomerBalance, Delivery, DeliveryStatus, DosageForm, ExpiryBucket, FinanceIntelligence, Fulfillment, FulfillmentStatus, InspectionStatus, IntelligenceInventory, IntelligenceOverview, InventoryItem, InventoryOperation, InventoryStatus, InventorySummary, Invoice, InvoiceStatus, LocationType, Manufacturer, ManufacturerStatus, MaintenanceState, MovementType, NotificationPage, Order, OrderStatus, Payment, PaymentMethod, Pharmacy, PharmacyPerformance, PharmacyStatus, Price, Product, ProductCategory, ProductPerformance, ProductStatus, ProductSupplier, Permission, PurchaseOrder, PurchaseOrderStatus, PurchaseReceipt, QualityBatch, QualityBatchDetail, QualityInspection, QualityIntelligence, QualitySummary, ReceivablesSummary, Role, StockLocation, StockMovement, StorageClass, Supplier, SupplierStatus, SupplierClaim, SupplierReturn, Tenant, User, Vehicle, VehicleStatus, Warehouse, WarehouseStatus } from "../types/api";

const pageQuery = (page: number, pageSize: number) => `page=${page}&page_size=${pageSize}`;
const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const getTenant = () => apiRequest<Tenant>("/api/v1/admin/tenant");
export type SystemStatus = { service: string; environment: string; database: string; redis: string; email_provider: string; email_configured: boolean; document_storage: string; build_version: string; migration_head: string; communications?: CommunicationsStatus };
export const getSystemStatus = () => apiRequest<SystemStatus>("/api/v1/admin/system/status");
export type CommunicationsStatus = { pending: number; processing: number; retrying: number; failed: number; dead_letter: number; sent_recent: number; oldest_pending_age_seconds: number | null; last_successful_dispatch: string | null; failed_items: Array<{ id: string; status: string; template_key: string; attempt_count: number; last_error_code: string | null; created_at: string }> };
export const getCommunicationsStatus = () => apiRequest<CommunicationsStatus>("/api/v1/admin/system/communications");
export const retryCommunication = (deliveryId: string) => apiRequest<void>(`/api/v1/admin/system/communications/${deliveryId}/retry`, { method: "POST" });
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
export const deletePharmacy = (pharmacyId: string) => apiRequest<void>(`/api/v1/pharmacies/${pharmacyId}`, { method: "DELETE" });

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
export const deleteManufacturer = (manufacturerId: string) => apiRequest<void>(`/api/v1/manufacturers/${manufacturerId}`, { method: "DELETE" });

export const getProducts = (page = 1, pageSize = 25, filters: { search?: string; status?: ProductStatus | ""; category?: ProductCategory | ""; manufacturer_id?: string; dosage_form?: DosageForm | ""; storage_class?: StorageClass | ""; supplier_id?: string } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Product>>(`/api/v1/products?${params}`);
};
export const createProduct = (data: ProductInput) => apiRequest<Product>("/api/v1/products", json("POST", data));
export const getProduct = (productId: string) => apiRequest<Product>(`/api/v1/products/${productId}`);
export const updateProduct = (productId: string, data: Omit<ProductInput, "product_code">) => apiRequest<Product>(`/api/v1/products/${productId}`, json("PATCH", data));
export const deleteProduct = (productId: string) => apiRequest<void>(`/api/v1/products/${productId}`, { method: "DELETE" });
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
export const deleteSupplier = (supplierId: string) => apiRequest<void>(`/api/v1/suppliers/${supplierId}`, { method: "DELETE" });
export const getSupplierProducts = (supplierId: string) => apiRequest<Product[]>(`/api/v1/suppliers/${supplierId}/products`);

export const getWarehouses = (page = 1, pageSize = 25, filters: { search?: string; status?: WarehouseStatus | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Warehouse>>(`/api/v1/warehouses?${params}`);
};
export const createWarehouse = (data: { warehouse_code: string; name: string; country_code?: string; region_code?: string | null; city?: string | null; address?: string | null }) => apiRequest<Warehouse>("/api/v1/warehouses", json("POST", data));
export const getWarehouse = (warehouseId: string) => apiRequest<Warehouse>(`/api/v1/warehouses/${warehouseId}`);
export const updateWarehouse = (warehouseId: string, data: { name?: string; country_code?: string; region_code?: string | null; city?: string | null; address?: string | null; status?: WarehouseStatus }) => apiRequest<Warehouse>(`/api/v1/warehouses/${warehouseId}`, json("PATCH", data));
export const deleteWarehouse = (warehouseId: string) => apiRequest<void>(`/api/v1/warehouses/${warehouseId}`, { method: "DELETE" });
export const getLocations = (warehouseId: string, page = 1, pageSize = 100) => apiRequest<ApiPage<StockLocation>>(`/api/v1/warehouses/${warehouseId}/locations?${pageQuery(page, pageSize)}`);
export const createLocation = (warehouseId: string, data: { location_code: string; name: string; location_type?: LocationType }) => apiRequest<StockLocation>(`/api/v1/warehouses/${warehouseId}/locations`, json("POST", data));
export const getLocation = (locationId: string) => apiRequest<StockLocation>(`/api/v1/locations/${locationId}`);
export const updateLocation = (locationId: string, data: { name?: string; location_type?: LocationType; status?: "active" | "inactive" }) => apiRequest<StockLocation>(`/api/v1/locations/${locationId}`, json("PATCH", data));
export const deleteLocation = (locationId: string) => apiRequest<void>(`/api/v1/locations/${locationId}`, { method: "DELETE" });
export const getBatches = (page = 1, pageSize = 25, filters: { search?: string; product_id?: string; status?: BatchStatus | ""; expiry_bucket?: ExpiryBucket | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Batch>>(`/api/v1/inventory/batches?${params}`);
};
export const createBatch = (data: { product_id: string; batch_number: string; manufacture_date?: string | null; expiry_date: string; supplier_id?: string | null; received_date?: string | null; status?: BatchStatus }) => apiRequest<Batch>("/api/v1/inventory/batches", json("POST", data));
export const getBatch = (batchId: string) => apiRequest<Batch>(`/api/v1/inventory/batches/${batchId}`);
export const getInventory = (page = 1, pageSize = 25, filters: { search?: string; product_id?: string; warehouse_id?: string; location_id?: string; batch_id?: string; status?: InventoryStatus | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<InventoryItem>>(`/api/v1/inventory?${params}`);
};
export const getInventorySummary = () => apiRequest<InventorySummary>("/api/v1/inventory/summary");
export const getInventoryMovements = (page = 1, pageSize = 25, filters: { product_id?: string; batch_id?: string; location_id?: string; movement_type?: MovementType | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<StockMovement>>(`/api/v1/inventory/movements?${params}`);
};
export const receiveStock = (data: { warehouse_id: string; location_id: string; product_id: string; batch_id?: string; batch_number?: string; manufacture_date?: string; expiry_date?: string; supplier_id?: string; received_date?: string; quantity: number; reference?: string }) => apiRequest<InventoryOperation>("/api/v1/inventory/receipts", json("POST", data));
export const adjustStock = (data: { location_id: string; product_id: string; batch_id: string; direction: "in" | "out"; quantity: number; reason: string; reference?: string }) => apiRequest<InventoryOperation>("/api/v1/inventory/adjustments", json("POST", data));
export const transferStock = (data: { source_location_id: string; destination_location_id: string; product_id: string; batch_id: string; quantity: number; reference?: string }) => apiRequest<InventoryOperation>("/api/v1/inventory/transfers", json("POST", data));

export const getQualitySummary = () => apiRequest<QualitySummary>("/api/v1/quality/summary");
export const getQualityBatches = (page = 1, pageSize = 100, filters: { quality_status?: BatchQualityStatus | ""; search?: string } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<QualityBatch>>(`/api/v1/quality/batches?${params}`);
};
export const getQualityBatch = (batchId: string) => apiRequest<QualityBatchDetail>(`/api/v1/quality/batches/${batchId}`);
export const startQualityReview = (batchId: string) => apiRequest<QualityBatchDetail>(`/api/v1/quality/batches/${batchId}/review`, { method: "POST" });
export const createQualityInspection = (batchId: string, data: { test_type: string; laboratory_reference?: string; test_date: string; result_summary?: string }) => apiRequest<QualityInspection>(`/api/v1/quality/batches/${batchId}/inspections`, json("POST", data));
export const completeQualityInspection = (inspectionId: string, data: { status: InspectionStatus; result_summary?: string }) => apiRequest<QualityInspection>(`/api/v1/quality/inspections/${inspectionId}/complete`, json("POST", data));
export const releaseQualityBatch = (batchId: string) => apiRequest<QualityBatchDetail>(`/api/v1/quality/batches/${batchId}/release`, { method: "POST" });
export const rejectQualityBatch = (batchId: string) => apiRequest<QualityBatchDetail>(`/api/v1/quality/batches/${batchId}/reject`, { method: "POST" });
export const getSupplierReturns = (page = 1, pageSize = 25, status = "") => { const params = new URLSearchParams(pageQuery(page, pageSize)); if (status) params.set("status", status); return apiRequest<ApiPage<SupplierReturn>>(`/api/v1/quality/supplier-returns?${params}`); };
export const getSupplierReturn = (returnId: string) => apiRequest<SupplierReturn>(`/api/v1/quality/supplier-returns/${returnId}`);
export const reviewSupplierReturn = (returnId: string) => apiRequest<SupplierReturn>(`/api/v1/quality/supplier-returns/${returnId}/review`, json("POST"));
export const approveSupplierReturn = (returnId: string, idempotencyKey: string) => apiRequest<SupplierReturn>(`/api/v1/quality/supplier-returns/${returnId}/approve?idempotency_key=${encodeURIComponent(idempotencyKey)}`, json("POST"));
export const dispatchSupplierReturn = (returnId: string, data: { shipment_reference: string; idempotency_key: string; lines: { return_line_id: string; quantity: number }[] }) => apiRequest<SupplierReturn>(`/api/v1/quality/supplier-returns/${returnId}/dispatch`, json("POST", data));
export const acknowledgeSupplierReturn = (returnId: string, idempotencyKey: string) => apiRequest<SupplierReturn>(`/api/v1/quality/supplier-returns/${returnId}/supplier-received?idempotency_key=${encodeURIComponent(idempotencyKey)}`, json("POST"));
export const getSupplierClaims = (page = 1, pageSize = 25, status = "") => { const params = new URLSearchParams(pageQuery(page, pageSize)); if (status) params.set("status", status); return apiRequest<ApiPage<SupplierClaim>>(`/api/v1/quality/supplier-claims?${params}`); };
export const createSupplierClaim = (returnId: string, notes?: string) => apiRequest<SupplierClaim>("/api/v1/quality/supplier-claims", json("POST", { return_id: returnId, notes }));
export const submitSupplierClaim = (claimId: string, idempotencyKey: string) => apiRequest<SupplierClaim>(`/api/v1/quality/supplier-claims/${claimId}/submit?idempotency_key=${encodeURIComponent(idempotencyKey)}`, json("POST"));
export const resolveSupplierClaim = (claimId: string, data: { resolution_type: string; resolution_reference?: string; resolution_notes?: string; replacement_expected_quantity?: number; idempotency_key: string }) => apiRequest<SupplierClaim>(`/api/v1/quality/supplier-claims/${claimId}/resolve`, json("POST", data));

const intelligenceQuery = (range = "last_30_days", dateFrom = "", dateTo = "") => {
  const params = new URLSearchParams({ range });
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);
  return params;
};
export const getIntelligenceOverview = (range?: string, dateFrom?: string, dateTo?: string) => apiRequest<IntelligenceOverview>(`/api/v1/intelligence/overview?${intelligenceQuery(range, dateFrom, dateTo)}`);
export const getIntelligenceInventory = (range?: string, dateFrom?: string, dateTo?: string) => apiRequest<IntelligenceInventory>(`/api/v1/intelligence/inventory?${intelligenceQuery(range, dateFrom, dateTo)}`);
export const getIntelligenceProducts = (range?: string, dateFrom?: string, dateTo?: string, sort = "value") => apiRequest<ProductPerformance[]>(`/api/v1/intelligence/products?${intelligenceQuery(range, dateFrom, dateTo)}&sort=${sort}`);
export const getIntelligencePharmacies = (range?: string, dateFrom?: string, dateTo?: string) => apiRequest<PharmacyPerformance[]>(`/api/v1/intelligence/pharmacies?${intelligenceQuery(range, dateFrom, dateTo)}`);
export const getIntelligenceFinance = (range?: string, dateFrom?: string, dateTo?: string) => apiRequest<FinanceIntelligence>(`/api/v1/intelligence/finance?${intelligenceQuery(range, dateFrom, dateTo)}`);
export const getIntelligenceQuality = (range?: string, dateFrom?: string, dateTo?: string) => apiRequest<QualityIntelligence>(`/api/v1/intelligence/quality?${intelligenceQuery(range, dateFrom, dateTo)}`);
export const getNotifications = (page = 1, pageSize = 25, unreadOnly = false) => apiRequest<NotificationPage>(`/api/v1/notifications?${pageQuery(page, pageSize)}&unread_only=${unreadOnly}`);
export const getNotificationUnreadCount = () => apiRequest<{ unread_count: number }>("/api/v1/notifications/unread-count");
export const markNotificationRead = (notificationId: string) => apiRequest<{ unread_count: number }>(`/api/v1/notifications/${notificationId}/read`, { method: "POST" });
export const markAllNotificationsRead = () => apiRequest<{ unread_count: number }>("/api/v1/notifications/read-all", { method: "POST" });

export const getPrices = (page = 1, pageSize = 25, filters: { product_id?: string; active?: boolean } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (filters.product_id) params.set("product_id", filters.product_id);
  if (filters.active !== undefined) params.set("active", String(filters.active));
  return apiRequest<ApiPage<Price>>(`/api/v1/pricing?${params}`);
};
export const createPrice = (data: { product_id: string; currency_code: string; unit_price: string; effective_from?: string; effective_to?: string | null; active?: boolean }) => apiRequest<Price>("/api/v1/pricing", json("POST", data));
export const updatePrice = (priceId: string, data: { unit_price?: string; effective_from?: string; effective_to?: string | null; active?: boolean }) => apiRequest<Price>(`/api/v1/pricing/${priceId}`, json("PATCH", data));
export const deletePrice = (priceId: string) => apiRequest<void>(`/api/v1/pricing/${priceId}`, { method: "DELETE" });
export const getOrders = (page = 1, pageSize = 25, filters: { search?: string; status?: OrderStatus | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (filters.search?.trim()) params.set("search", filters.search.trim());
  if (filters.status) params.set("status", filters.status);
  return apiRequest<ApiPage<Order>>(`/api/v1/orders?${params}`);
};
export const getOrder = (orderId: string) => apiRequest<Order>(`/api/v1/orders/${orderId}`);
export const createOrder = (data: { pharmacy_id: string; lines: { product_id: string; quantity: number }[]; customer_reference?: string; notes?: string }) => apiRequest<Order>("/api/v1/orders", json("POST", data));
export const updateOrder = (orderId: string, data: { lines?: { product_id: string; quantity: number }[]; customer_reference?: string | null; notes?: string | null }) => apiRequest<Order>(`/api/v1/orders/${orderId}`, json("PATCH", data));
export const submitOrder = (orderId: string) => apiRequest<Order>(`/api/v1/orders/${orderId}/submit`, { method: "POST" });
export const confirmOrder = (orderId: string) => apiRequest<Order>(`/api/v1/orders/${orderId}/confirm`, { method: "POST" });
export const allocateOrder = (orderId: string) => apiRequest<Order>(`/api/v1/orders/${orderId}/allocate`, { method: "POST" });
export const cancelOrder = (orderId: string) => apiRequest<Order>(`/api/v1/orders/${orderId}/cancel`, { method: "POST" });
export const deleteOrder = (orderId: string) => apiRequest<void>(`/api/v1/orders/${orderId}`, { method: "DELETE" });
export const getAvailability = (productId: string) => apiRequest<Availability>(`/api/v1/orders/availability?product_id=${encodeURIComponent(productId)}`);

export const getFulfillments = (page = 1, pageSize = 25, status: FulfillmentStatus | "" = "") => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (status) params.set("status", status);
  return apiRequest<ApiPage<Fulfillment>>(`/api/v1/fulfillments?${params}`);
};
export const getFulfillment = (fulfillmentId: string) => apiRequest<Fulfillment>(`/api/v1/fulfillments/${fulfillmentId}`);
export const fulfillOrder = (orderId: string, warehouse_id: string) => apiRequest<Fulfillment>(`/api/v1/orders/${orderId}/fulfill`, json("POST", { warehouse_id }));
export const getDeliveries = (page = 1, pageSize = 25, filters: { search?: string; status?: DeliveryStatus | "" } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<Delivery>>(`/api/v1/deliveries?${params}`);
};
export const getDelivery = (deliveryId: string) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}`);
export const createDelivery = (data: { fulfillment_id: string; planned_date?: string | null; delivery_notes?: string | null }) => apiRequest<Delivery>("/api/v1/deliveries", json("POST", data));
export const updateDelivery = (deliveryId: string, data: { vehicle_id?: string | null; planned_date?: string | null; delivery_notes?: string | null }) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}`, json("PATCH", data));
export const readyDelivery = (deliveryId: string) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}/ready`, { method: "POST" });
export const dispatchDelivery = (deliveryId: string) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}/dispatch`, { method: "POST" });
export const deliverDelivery = (deliveryId: string) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}/deliver`, { method: "POST" });
export const cancelDelivery = (deliveryId: string) => apiRequest<Delivery>(`/api/v1/deliveries/${deliveryId}/cancel`, { method: "POST" });
export const getVehicles = (page = 1, pageSize = 100, status: VehicleStatus | "" = "") => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (status) params.set("status", status);
  return apiRequest<ApiPage<Vehicle>>(`/api/v1/vehicles?${params}`);
};
export const createVehicle = (data: { vehicle_code: string; registration_plate: string; vehicle_type: string; capacity_notes?: string | null }) => apiRequest<Vehicle>("/api/v1/vehicles", json("POST", data));
export const updateVehicle = (vehicleId: string, data: { registration_plate?: string; vehicle_type?: string; capacity_notes?: string | null; status?: VehicleStatus; maintenance_state?: MaintenanceState }) => apiRequest<Vehicle>(`/api/v1/vehicles/${vehicleId}`, json("PATCH", data));
export const deleteVehicle = (vehicleId: string) => apiRequest<void>(`/api/v1/vehicles/${vehicleId}`, { method: "DELETE" });

export const getInvoices = (page = 1, pageSize = 25, filters: { search?: string; status?: InvoiceStatus | ""; pharmacy_id?: string; overdue?: boolean } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value !== undefined && value !== "") params.set(key, String(value)); });
  return apiRequest<ApiPage<Invoice>>(`/api/v1/invoices?${params}`);
};
export const getInvoice = (invoiceId: string) => apiRequest<Invoice>(`/api/v1/invoices/${invoiceId}`);
export const createInvoice = (orderId: string, dueDate: string) => apiRequest<Invoice>(`/api/v1/orders/${orderId}/invoice`, json("POST", { due_date: dueDate }));
export const issueInvoice = (invoiceId: string) => apiRequest<Invoice>(`/api/v1/invoices/${invoiceId}/issue`, { method: "POST" });
export const voidInvoice = (invoiceId: string) => apiRequest<Invoice>(`/api/v1/invoices/${invoiceId}/void`, { method: "POST" });
export const getPayments = (page = 1, pageSize = 25, pharmacyId = "") => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  if (pharmacyId) params.set("pharmacy_id", pharmacyId);
  return apiRequest<ApiPage<Payment>>(`/api/v1/payments?${params}`);
};
export const getPayment = (paymentId: string) => apiRequest<Payment>(`/api/v1/payments/${paymentId}`);
export const createPayment = (data: { pharmacy_id: string; amount: string; currency_code: string; payment_method: PaymentMethod; payment_date: string; external_reference?: string; note?: string }) => apiRequest<Payment>("/api/v1/payments", json("POST", data));
export const allocatePayment = (paymentId: string, data: { invoice_id: string; amount: string }) => apiRequest<Payment>(`/api/v1/payments/${paymentId}/allocations`, json("POST", data));
export const getReceivablesSummary = () => apiRequest<ReceivablesSummary>("/api/v1/receivables/summary");
export const getCustomerBalances = (page = 1, pageSize = 25) => apiRequest<ApiPage<CustomerBalance>>(`/api/v1/receivables/customers?${pageQuery(page, pageSize)}`);
export const getPharmacyBalance = (pharmacyId: string) => apiRequest<ReceivablesSummary>(`/api/v1/receivables/pharmacies/${pharmacyId}`);
export const getCreditControlSummary = () => apiRequest<CreditControlSummary>("/api/v1/finance/receivables/summary");
export const getCreditReceivables = (page = 1, pageSize = 100) => apiRequest<ApiPage<CreditReceivable>>(`/api/v1/finance/receivables?${pageQuery(page, pageSize)}`);
export const getCreditHolds = () => apiRequest<CreditHold[]>("/api/v1/finance/credit-control/holds");
export const recordCreditContact = (data: { pharmacy_id: string; invoice_id?: string; channel: string; outcome: string; notes?: string }) => apiRequest<CreditContactAttempt>("/api/v1/finance/credit-control/contact-attempts", json("POST", data));
export const grantCreditGrace = (data: { invoice_id: string; contact_attempt_id: string; grace_days?: number; reason: string }) => apiRequest<CreditGracePeriod>("/api/v1/finance/credit-control/grace", json("POST", data));
export const placeCreditHold = (data: { pharmacy_id: string; reason: string; notes?: string }) => apiRequest<CreditHold>("/api/v1/finance/credit-control/holds", json("POST", data));
export const releaseCreditHold = (holdId: string, reason: string) => apiRequest<CreditHold>(`/api/v1/finance/credit-control/holds/${holdId}/release`, json("POST", { reason }));

export const getPurchaseOrders = (page = 1, pageSize = 25, filters: { search?: string; status?: PurchaseOrderStatus | ""; supplier_id?: string } = {}) => {
  const params = new URLSearchParams(pageQuery(page, pageSize));
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return apiRequest<ApiPage<PurchaseOrder>>(`/api/v1/purchase-orders?${params}`);
};
export const getPurchaseOrder = (orderId: string) => apiRequest<PurchaseOrder>(`/api/v1/purchase-orders/${orderId}`);
export const createPurchaseOrder = (data: { supplier_id: string; expected_delivery_date?: string; supplier_reference?: string; internal_note?: string; lines: { product_id: string; quantity: number; unit_cost: string }[] }) => apiRequest<PurchaseOrder>("/api/v1/purchase-orders", json("POST", data));
export const updatePurchaseOrder = (orderId: string, data: { expected_delivery_date?: string | null; supplier_reference?: string | null; internal_note?: string | null; lines?: { product_id: string; quantity: number; unit_cost: string }[] }) => apiRequest<PurchaseOrder>(`/api/v1/purchase-orders/${orderId}`, json("PATCH", data));
export const submitPurchaseOrder = (orderId: string) => apiRequest<PurchaseOrder>(`/api/v1/purchase-orders/${orderId}/submit`, { method: "POST" });
export const approvePurchaseOrder = (orderId: string) => apiRequest<PurchaseOrder>(`/api/v1/purchase-orders/${orderId}/approve`, { method: "POST" });
export const cancelPurchaseOrder = (orderId: string) => apiRequest<PurchaseOrder>(`/api/v1/purchase-orders/${orderId}/cancel`, { method: "POST" });
export const deletePurchaseOrder = (orderId: string) => apiRequest<void>(`/api/v1/purchase-orders/${orderId}`, { method: "DELETE" });
export const receivePurchaseOrder = (orderId: string, data: { purchase_order_line_id: string; warehouse_id: string; location_id: string; quantity: number; batch_id?: string; batch_number?: string; manufacture_date?: string; expiry_date?: string; received_date?: string; supplier_document_reference?: string; idempotency_key: string }) => apiRequest<PurchaseReceipt>(`/api/v1/purchase-orders/${orderId}/receive`, json("POST", data));
export const getPurchaseReceipts = (page = 1, pageSize = 25) => apiRequest<ApiPage<PurchaseReceipt>>(`/api/v1/purchase-receipts?${pageQuery(page, pageSize)}`);
