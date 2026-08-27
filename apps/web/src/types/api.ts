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
