export type ApiPage<T> = {
  items: T[];
  page: number;
  page_size: number;
  total: number;
};

export type SessionUser = {
  id: string;
  tenant_id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  permissions: string[];
};

export type Tenant = {
  id: string;
  legal_name: string;
  display_name: string;
  slug: string;
  status: "active" | "inactive";
  country_code: string;
  default_currency_code: string;
  default_timezone: string;
  created_at: string;
  updated_at: string;
};

export type User = {
  id: string;
  tenant_id: string;
  email: string;
  first_name: string;
  last_name: string;
  status: "active" | "inactive";
  created_at: string;
  updated_at: string;
};

export type Role = {
  id: string;
  tenant_id: string;
  name: string;
  key: string;
  description: string | null;
  status: "active" | "inactive";
  permission_codes: string[];
  created_at: string;
  updated_at: string;
};

export type Permission = { code: string; description: string };

export type AuditEvent = {
  id: string;
  tenant_id: string;
  actor_user_id: string;
  action_code: string;
  target_type: string;
  target_id: string | null;
  request_id: string;
  occurred_at: string;
  metadata: Record<string, string>;
};

export type PharmacyStatus = "active" | "inactive" | "suspended";

export type Pharmacy = {
  id: string;
  tenant_id: string;
  legal_name: string;
  trade_name: string | null;
  customer_code: string;
  status: PharmacyStatus;
  country_code: string;
  region_code: string | null;
  region_name: string | null;
  locality: string | null;
  postal_address: string | null;
  latitude: string | null;
  longitude: string | null;
  business_phone: string | null;
  business_email: string | null;
  created_at: string;
  updated_at: string;
};

export type ProductCategory = "medicine" | "medical_device" | "consumable" | "para_pharmaceutical";
export type DosageForm = "tablet" | "capsule" | "syrup" | "solution" | "injection" | "cream" | "ointment" | "drops" | "inhalation" | "powder";
export type StorageClass = "ambient" | "refrigerated" | "frozen" | "controlled";
export type ProductStatus = "active" | "inactive" | "discontinued";
export type ManufacturerStatus = "active" | "inactive";
export type SupplierStatus = "active" | "inactive";

export type Manufacturer = {
  id: string;
  tenant_id: string;
  name: string;
  country_code: string;
  status: ManufacturerStatus;
  created_at: string;
  updated_at: string;
};

export type Supplier = {
  id: string;
  tenant_id: string;
  supplier_code: string;
  legal_name: string;
  display_name: string | null;
  country_code: string;
  business_phone: string | null;
  business_email: string | null;
  address: string | null;
  status: SupplierStatus;
  product_count: number;
  created_at: string;
  updated_at: string;
};

export type Product = {
  id: string;
  tenant_id: string;
  product_code: string;
  commercial_name: string;
  generic_name: string | null;
  category: ProductCategory;
  strength: string | null;
  dosage_form: DosageForm | null;
  presentation: string | null;
  manufacturer_id: string | null;
  manufacturer_name: string | null;
  country_of_manufacture: string | null;
  barcode_gtin: string | null;
  registration_reference: string | null;
  storage_class: StorageClass;
  status: ProductStatus;
  supplier_count: number;
  created_at: string;
  updated_at: string;
};

export type ProductSupplier = {
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  supplier_product_code: string | null;
  is_preferred: boolean;
};

export type WarehouseStatus = "active" | "inactive";
export type LocationStatus = "active" | "inactive";
export type LocationType = "storage" | "cold_room" | "quarantine" | "returns" | "staging";
export type BatchStatus = "active" | "blocked";
export type MovementType = "receipt" | "adjustment_in" | "adjustment_out" | "transfer_in" | "transfer_out";
export type InventoryStatus = "available" | "near_expiry" | "expired" | "out_of_stock";
export type ExpiryBucket = "expired" | "within_30_days" | "within_60_days" | "within_90_days" | "over_90_days";

export type Warehouse = {
  id: string; tenant_id: string; warehouse_code: string; name: string; status: WarehouseStatus;
  country_code: string; region_code: string | null; city: string | null; address: string | null;
  location_count: number; created_at: string; updated_at: string;
};
export type StockLocation = {
  id: string; tenant_id: string; warehouse_id: string; location_code: string; name: string;
  location_type: LocationType; status: LocationStatus; created_at: string; updated_at: string;
};
export type Batch = {
  id: string; tenant_id: string; product_id: string; product_code: string; product_name: string;
  batch_number: string; manufacture_date: string | null; expiry_date: string; supplier_id: string | null;
  supplier_name: string | null; received_date: string | null; status: BatchStatus; quantity: number;
  expiry_days: number; expiry_bucket: ExpiryBucket; created_at: string; updated_at: string;
};
export type InventoryItem = {
  tenant_id: string; location_id: string; warehouse_id: string; product_id: string; batch_id: string;
  warehouse_code: string; warehouse_name: string; location_code: string; location_name: string;
  product_code: string; product_name: string; batch_number: string; expiry_date: string;
  quantity: number; status: InventoryStatus; expiry_days: number; expiry_bucket: ExpiryBucket;
};
export type InventorySummary = {
  stocked_products: number; total_units: number; near_expiry_batches: number;
  expired_batches: number; warehouse_count: number;
};
export type StockMovement = {
  id: string; tenant_id: string; product_id: string; batch_id: string; source_location_id: string | null;
  destination_location_id: string | null; quantity: number; movement_type: MovementType;
  movement_group_id: string | null; reference: string | null; reason: string | null;
  actor_user_id: string; occurred_at: string; created_at: string;
};
export type InventoryOperation = { balances: InventoryItem[]; movements: StockMovement[] };

export type Price = {
  id: string; tenant_id: string; product_id: string; product_code: string; product_name: string;
  currency_code: string; unit_price: string; effective_from: string; effective_to: string | null;
  active: boolean; created_at: string; updated_at: string;
};
export type OrderStatus = "draft" | "submitted" | "confirmed" | "cancelled";
export type AllocationStatus = "unallocated" | "allocated";
export type ReservationStatus = "active" | "released";
export type OrderLine = {
  id: string; product_id: string; product_code: string; product_name: string;
  requested_quantity: number; unit_price: string; line_subtotal: string; available_quantity: number | null;
};
export type Reservation = {
  id: string; batch_id: string; batch_number: string; location_id: string; location_code: string;
  quantity: number; status: ReservationStatus; released_at: string | null; created_at: string;
};
export type Order = {
  id: string; tenant_id: string; pharmacy_id: string; pharmacy_code: string; pharmacy_name: string;
  order_number: string; status: OrderStatus; allocation_status: AllocationStatus; currency_code: string;
  subtotal: string; grand_total: string; customer_reference: string | null; notes: string | null;
  created_by: string; created_at: string; updated_at: string; submitted_at: string | null;
  confirmed_at: string | null; cancelled_at: string | null; lines: OrderLine[]; reservations: Reservation[];
};
export type Availability = { product_id: string; on_hand: number; reserved: number; available: number };
