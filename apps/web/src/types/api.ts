export type ApiPage<T> = {
  items: T[];
  page: number;
  page_size: number;
  total: number;
};

export type PortalRole = "pharmacy_admin" | "cashier" | "buyer" | "viewer";
export type PortalMe = {
  portal_user_id: string;
  tenant_id: string;
  pharmacy_id: string;
  pharmacy_name: string;
  customer_code: string;
  pharmacy_status: "active" | "inactive" | "suspended";
  email: string;
  role: PortalRole;
  capabilities: string[];
};
export type PortalCatalogItem = {
  id: string;
  product_code: string;
  commercial_name: string;
  generic_name: string | null;
  category: string;
  strength: string | null;
  dosage_form: string | null;
  presentation: string | null;
  manufacturer_name: string | null;
  currency_code: string;
  unit_price: string | number | null;
  availability: number;
};
export type PortalCatalogPage = ApiPage<PortalCatalogItem>;
export type PortalOrderLine = { order_line_id: string; product_id: string; product_code: string; product_name: string; quantity: number; unit_price: string | number; line_total: string | number };
export type PortalTimelineEvent = { key: string; label: string; occurred_at: string };
export type PortalOrder = { id: string; order_number: string; status: string; currency_code: string; subtotal: string | number; grand_total: string | number; customer_reference: string | null; created_at: string; submitted_at: string | null; confirmed_at: string | null; cancelled_at: string | null; lines: PortalOrderLine[]; timeline: PortalTimelineEvent[] };
export type PortalOrderPage = ApiPage<PortalOrder>;
export type PortalReorderItem = { product_id: string; product_code: string; product_name: string; quantity: number; unit_price: string | number | null; currency_code: string; availability: number; eligible: boolean; reason: string | null };
export type PortalReorderPage = { order_id: string; items: PortalReorderItem[] };
export type PortalDelivery = { id: string; delivery_number: string; order_number: string; status: string; planned_date: string | null; dispatched_at: string | null; delivered_at: string | null };
export type PortalInvoice = { id: string; invoice_number: string; order_number: string; status: string; currency_code: string; grand_total: string | number; amount_paid: string | number; outstanding: string | number; issue_date: string | null; due_date: string; lines: { product_code: string; product_name: string; quantity: number; unit_price: string | number; line_total: string | number }[]; payments: { payment_number: string; amount: string | number; created_at: string }[] };
export type PortalFinanceSummary = { currency_code: string; outstanding: string | number; overdue: string | number; unpaid_invoice_count: number; overdue_invoice_count: number };
export type PortalNotification = { id: string; notification_type: string; title: string; message: string; severity: string; entity_type: string | null; entity_id: string | null; read_at: string | null; created_at: string };
export type PortalNotificationPage = ApiPage<PortalNotification> & { unread_count: number };
export type PortalInvitationPreview = { status: "valid" | "expired" | "revoked" | "accepted" | "pharmacy_inactive" | "pharmacy_suspended" | "invalid"; email: string | null; pharmacy_name: string | null; expires_at: string | null };
export type FeatureEntitlement = { feature_code: string; state: "locked" | "unlocked"; source: "manual" | "automatic"; metric: "fulfilled_order_count" | "fulfilled_order_value" | "manual" | null; threshold: string | number | null; progress: string | number | null };
export type FeatureEntitlementPage = { workspace_id: string; workspace_type: "pharmacy" | "medical_practice" | "clinic" | "hospital"; items: FeatureEntitlement[] };
export type PharmacyProduct = { id: string; name: string; barcode_gtin: string | null; manufacturer: string | null; dosage_form: string | null; pack_size: string | null; stock_unit: string; active: boolean; retail_price: string | number | null; total_quantity: number; usable_quantity: number; low_stock: boolean; reorder_point: number | null; target_stock: number | null };
export type PharmacySummary = { products: number; units: number; low_stock: number; out_of_stock: number; expiring: number; expired: number };
export type PharmacyBatch = { id: string; product_id: string; lot_number: string; expiry_date: string; received_date: string; quantity: number; usable_quantity: number; disposed_quantity: number; expired: boolean; days_to_expiry: number };
export type PharmacyProductDetail = PharmacyProduct & { batches: PharmacyBatch[] };
export type PharmacyMovement = { id: string; product_id: string; product_name: string; batch_id: string; lot_number: string; quantity: number; direction: string; movement_type: string; reference: string | null; reason: string | null; occurred_at: string };
export type PharmacyReorderPolicy = { id: string; product_id: string; reorder_point: number; target_stock: number; enabled: boolean; current_usable_quantity?: number; product_name?: string };
export type PharmacySalesAnalytics = { from_date: string; to_date: string; source: "all" | "walk_in" | "marketplace"; completed_sales: number; gross_sales: string | number; voids: string | number; returns: string | number; net_sales: string | number; cogs: string | number | null; gross_profit: string | number | null; gross_margin_percent: string | number | null; cost_coverage_percent: string | number; payment_mix: { method: string; amount: string | number }[]; trend: { day: string; quantity: number; revenue: string | number }[]; best_sellers: { product_id: string; product_name: string; quantity: number; revenue: string | number; cogs: string | number | null; cost_complete: boolean }[] };
export type PharmacyStockAnalytics = { usable_stock_value: string | number; expired_cost_exposure: string | number; expiry_loss: string | number | null; damaged_loss: string | number | null; unknown_cost_units: number; near_expiry_products: number; low_stock_products: number; out_of_stock_products: number; products: { product_id: string; product_name: string; catalog_product_id: string | null; usable_quantity: number; expired_quantity: number; known_stock_value: string | number; expired_cost_exposure: string | number; unknown_cost_units: number; reorder_point: number | null; target_stock: number | null; last_sold_at: string | null; last_received_at: string | null; units_sold_lookback: number; average_daily_sales: string | number; estimated_days_cover: string | number | null; slow_moving: boolean; dead_stock: boolean }[] };
export type PharmacyIntelligence = { overview: { today_sales: number; today_revenue: string | number; gross_profit: string | number | null; usable_stock_value: string | number; low_stock_products: number; out_of_stock_products: number; near_expiry_products: number; open_stock_count_discrepancies: number }; sales: PharmacySalesAnalytics; stock: PharmacyStockAnalytics; reorder: { product_id: string; product_name: string; current_stock: number; reorder_point: number; target_stock: number; average_daily_sales: string | number; estimated_days_cover: string | number | null; suggested_quantity: number; reason: string; can_add_to_distributor_cart: boolean }[] };
export type PharmacyStockCountLine = { id: string; product_id: string; product_name: string; batch_id: string; system_quantity_snapshot: number; system_quantity_at_completion: number | null; counted_quantity: number | null; variance: number | null; reason: string | null; adjustment_movement_id: string | null };
export type PharmacyStockCount = { id: string; pharmacy_id: string; status: string; count_type: string; created_by: string; started_at: string | null; completed_at: string | null; notes: string | null; lines: PharmacyStockCountLine[] };
export type PharmacyStockCountPage = ApiPage<PharmacyStockCount>;
export type PharmacyRetailReturn = { id: string; pharmacy_id: string; sale_id: string; status: string; reason: string; refund_method: string | null; refund_status: string; created_at: string; updated_at: string; lines: { id: string; sale_line_id: string; product_id: string; product_name: string; quantity: number; refund_amount: string | number; cost_complete: boolean }[]; restocks: { id: string; return_line_id: string; batch_id: string; quantity: number; condition: string; created_at: string }[] };
export type PharmacyRetailReturnPage = ApiPage<PharmacyRetailReturn>;
export type ReturnLineRequest = { order_line_id: string; quantity: number };
export type PortalReturn = { id: string; pharmacy_id: string; order_id: string; category: "medicine" | "equipment"; status: string; reason: string; rejected_reason: string | null; created_at: string; updated_at: string; lines: { id: string; order_line_id: string; product_id: string; quantity: number }[]; receipts: { id: string; return_line_id: string; product_id: string; batch_id: string; location_id: string; quantity: number; quality_status: string; sellable_quantity: number; restocked_at: string | null }[] };
export type PortalReturnPage = ApiPage<PortalReturn>;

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
export type BatchQualityStatus = "quarantined" | "under_review" | "released" | "rejected";
export type MovementType = "receipt" | "adjustment_in" | "adjustment_out" | "transfer_in" | "transfer_out" | "order_fulfillment";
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
  supplier_name: string | null; received_date: string | null; status: BatchStatus; quality_status: BatchQualityStatus; quantity: number;
  expiry_days: number; expiry_bucket: ExpiryBucket; created_at: string; updated_at: string;
};
export type InventoryItem = {
  tenant_id: string; location_id: string; warehouse_id: string; product_id: string; batch_id: string;
  warehouse_code: string; warehouse_name: string; location_code: string; location_name: string;
  product_code: string; product_name: string; batch_number: string; expiry_date: string;
  quantity: number; status: InventoryStatus; quality_status: BatchQualityStatus; expiry_days: number; expiry_bucket: ExpiryBucket;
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
export type ReservationStatus = "active" | "released" | "consumed";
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
export type Availability = { product_id: string; on_hand: number; reserved: number; quarantined: number; released_usable: number; available: number };

export type InspectionStatus = "pending" | "passed" | "failed";

export type IntelligenceRange = { key: string; start: string; end: string };
export type IntelligenceOverview = {
  date_range: IntelligenceRange;
  currency_code: string;
  orders: Record<string, number>;
  commercial: Record<string, string>;
  customers: Record<string, number>;
  inventory: Record<string, number>;
  quality: Record<string, number>;
  finance: FinanceSummary;
  purchasing: Record<string, number | string>;
  logistics: Record<string, number>;
};
export type IntelligenceInventory = {
  date_range: IntelligenceRange;
  totals: Record<string, number>;
  expiry: Record<string, number>;
  by_warehouse: Array<Record<string, string | number>>;
  out_of_stock_products: Array<Record<string, string | number>>;
};
export type ProductPerformance = { product_id: string; product_code: string; product_name: string; quantity_ordered: number; quantity_fulfilled: number; confirmed_order_value: string; ordering_pharmacies: number };
export type PharmacyPerformance = { pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; confirmed_order_value: string; confirmed_orders: number; last_order_at: string | null };
export type FinanceSummary = { issued_invoice_value: string; payments_received: string; outstanding_receivables: string; overdue_receivables: string; aging: Record<string, string> };
export type FinanceIntelligence = FinanceSummary & { date_range: IntelligenceRange };
export type QualityIntelligence = { date_range: IntelligenceRange; current_states: Record<string, number>; completed_in_range: Record<string, number>; missing_completion: number };
export type Notification = { id: string; notification_type: string; title: string; message: string; severity: "info" | "success" | "warning" | "critical"; entity_type: string | null; entity_id: string | null; read_at: string | null; created_at: string };
export type NotificationPage = ApiPage<Notification> & { unread_count: number };
export type QualitySummary = { quarantined: number; under_review: number; released: number; rejected: number; storage_configured: boolean };
export type QualityBatch = {
  id: string; tenant_id: string; product_id: string; product_code: string; product_name: string;
  batch_number: string; expiry_date: string; quantity: number; quality_status: BatchQualityStatus;
  inspection_status: string; inspection_count: number; certificate_count: number; supplier_name: string | null;
  created_at: string; updated_at: string;
};
export type QualityInspection = {
  id: string; tenant_id: string; batch_id: string; product_id: string; test_type: string;
  status: InspectionStatus; laboratory_reference: string | null; test_date: string;
  result_summary: string | null; created_by: string; reviewed_by: string | null;
  created_at: string; reviewed_at: string | null; updated_at: string;
};
export type QualityCertificate = {
  id: string; tenant_id: string; batch_id: string; product_id: string; inspection_id: string | null;
  certificate_type: string; certificate_number: string | null; issuing_entity: string;
  issue_date: string; expiry_date: string | null; original_filename: string; content_type: string | null;
  size_bytes: number | null; has_document: boolean; created_at: string;
};
export type QualityBatchDetail = QualityBatch & { inspections: QualityInspection[]; certificates: QualityCertificate[] };
export type SupplierReturnStatus = "draft" | "under_review" | "approved" | "ready_to_return" | "dispatched" | "supplier_received" | "reconciling" | "closed" | "cancelled";
export type SupplierReturnLine = { id: string; disposition_id: string; receipt_line_id: string; product_id: string; batch_id: string; warehouse_id: string; location_id: string; rejected_quantity: number; returned_quantity: number; rejection_reason: string; original_acquisition_unit_cost: string | number | null; currency_code: string | null; created_at: string };
export type SupplierReturn = { id: string; tenant_id: string; reference: string; status: SupplierReturnStatus; supplier_id: string; purchase_order_id: string; receipt_id: string; notes: string | null; created_by: string; approved_by: string | null; created_at: string; approved_at: string | null; dispatched_at: string | null; supplier_received_at: string | null; closed_at: string | null; lines: SupplierReturnLine[]; shipments: { id: string; shipment_reference: string; status: string; dispatched_at: string; supplier_received_at: string | null; lines: { return_line_id: string; quantity: number }[] }[] };
export type SupplierClaim = { id: string; tenant_id: string; return_id: string; reference: string; status: string; claimed_quantity: number; claim_value: string | number | null; currency_code: string | null; resolution_type: string | null; resolution_reference: string | null; resolution_notes: string | null; replacement_expected_quantity: number; replacement_received_quantity: number; replacement_receipt_id: string | null; created_at: string; submitted_at: string | null; resolved_at: string | null };

export type RecallStatus = "draft" | "under_review" | "active" | "closing" | "closed" | "cancelled";
export type RecallRecipient = {
  id: string; pharmacy_id: string | null; workspace_id: string | null; customer_name: string;
  customer_type: string; order_id: string; delivery_id: string; batch_id: string; product_name: string;
  lot_number: string; quantity_delivered: number; reported_remaining: number | null; quantity_returned: number;
  contact_status: string; acknowledgement_status: string; acknowledged_at: string | null;
  first_notified_at: string | null;
};
export type RecallCase = {
  id: string; tenant_id: string; reference: string; status: RecallStatus; source_authority: string;
  official_reference: string; notice_received_at: string; effective_at: string | null;
  target_action_deadline: string | null; reason: string; instructions: string; activated_at: string | null;
  closed_at: string | null; closure_notes: string | null; financial_status: string;
  affected_customers: number; acknowledged_customers: number; units_delivered: number;
  units_reported_remaining: number; units_returned: number;
  batches: Array<{ id: string; batch_id: string; product_id: string; product_code: string; product_name: string; lot_number: string; expiry_date: string; quantity_on_hand_at_activation: number | null; status: string }>;
  recipients: RecallRecipient[];
  returns: Array<{ id: string; recipient_id: string; batch_id: string; quantity: number; location_id: string; status: string; received_by: string; received_at: string }>;
  financial_links: Array<{ id: string; recipient_id: string | null; credit_note_id: string | null; status: string; amount: string | number; currency_code: string; external_reference: string | null; linked_by: string; created_at: string }>;
  timeline: Array<{ id: string; event_type: string; actor_user_id: string | null; details: Record<string, unknown>; created_at: string }>;
};
export type BatchTrace = {
  batch_id: string; product_id: string; product_code: string; product_name: string; lot_number: string;
  expiry_date: string; current_physical_quantity: number; current_quarantine_quantity: number;
  supplier_receipts: Array<Record<string, unknown>>; allocated_orders: Array<Record<string, unknown>>;
  deliveries: Array<Record<string, unknown>>; customers: Array<Record<string, unknown>>;
  returns: Array<Record<string, unknown>>;
};

export type FulfillmentStatus = "pending" | "prepared" | "dispatched" | "delivered" | "cancelled";
export type FulfillmentLine = { id: string; reservation_id: string; order_line_id: string; product_id: string; product_code: string; product_name: string; batch_id: string; batch_number: string; location_id: string; location_code: string; quantity: number; created_at: string };
export type Fulfillment = { id: string; tenant_id: string; order_id: string; order_number: string; pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; warehouse_id: string; warehouse_name: string; status: FulfillmentStatus; created_by: string; prepared_by: string | null; prepared_at: string | null; dispatched_at: string | null; delivered_at: string | null; created_at: string; updated_at: string; lines: FulfillmentLine[] };
export type DeliveryStatus = "planned" | "ready" | "dispatched" | "delivered" | "cancelled";
export type Delivery = { id: string; tenant_id: string; delivery_number: string; fulfillment_id: string; order_id: string; order_number: string; pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; vehicle_id: string | null; vehicle_code: string | null; status: DeliveryStatus; planned_date: string | null; assigned_at: string | null; dispatched_at: string | null; delivered_at: string | null; delivery_notes: string | null; created_by: string; delivered_by: string | null; created_at: string; updated_at: string };
export type VehicleStatus = "available" | "on_mission" | "maintenance" | "unavailable";
export type MaintenanceState = "current" | "due" | "overdue";
export type Vehicle = { id: string; tenant_id: string; vehicle_code: string; registration_plate: string; vehicle_type: string; capacity_notes: string | null; status: VehicleStatus; maintenance_state: MaintenanceState; created_at: string; updated_at: string };

export type InvoiceStatus = "draft" | "issued" | "partially_paid" | "paid" | "void";
export type InvoiceLine = { id: string; product_id: string; product_code: string; product_name: string; strength: string | null; presentation: string | null; quantity: number; unit_price: string; line_total: string };
export type InvoiceAllocation = { id: string; payment_id: string; payment_number: string; amount: string; created_at: string };
export type Invoice = { id: string; tenant_id: string; invoice_number: string; order_id: string; order_number: string; pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; pharmacy_address: string | null; status: InvoiceStatus; currency_code: string; subtotal: string; grand_total: string; amount_paid: string; outstanding: string; overdue: boolean; issue_date: string | null; due_date: string; issued_at: string | null; voided_at: string | null; created_by: string; created_at: string; updated_at: string; lines: InvoiceLine[]; allocations: InvoiceAllocation[] };
export type PaymentMethod = "cash" | "bank_transfer" | "cheque" | "other";
export type PaymentAllocation = { id: string; invoice_id: string; invoice_number: string; amount: string; created_at: string };
export type Payment = { id: string; tenant_id: string; payment_number: string; pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; amount: string; amount_allocated: string; amount_unallocated: string; currency_code: string; payment_method: PaymentMethod; payment_date: string; external_reference: string | null; note: string | null; received_by: string; status: string; created_at: string; updated_at: string; allocations: PaymentAllocation[] };
export type CustomerBalance = { pharmacy_id: string; pharmacy_code: string; pharmacy_name: string; currency_code: string; total_invoiced: string; total_paid: string; outstanding: string; overdue: string; open_invoice_count: number };
export type ReceivablesSummary = { currency_code: string; total_invoiced: string; total_paid: string; outstanding: string; overdue: string; customers_with_balance: number; overdue_invoice_count: number };
export type CreditControlSummary = { currency_code: string; outstanding: string; overdue: string; grace_amount: string; customers_on_hold: number; open_invoice_count: number };
export type CreditReceivable = { invoice_id: string; invoice_number: string; pharmacy_id: string; pharmacy_name: string; currency_code: string; grand_total: string; amount_paid: string; outstanding: string; due_date: string; status: string; days_overdue: number; aging_bucket: string; state: string; active_grace_until: string | null; hold_active: boolean; hold_eligible_for_review: boolean };
export type CreditContactAttempt = { id: string; pharmacy_id: string; invoice_id: string | null; channel: string; outcome: string; notes: string | null; promised_payment_date: string | null; created_at: string };
export type CreditGracePeriod = { id: string; invoice_id: string; grace_days_snapshot: number; grace_until: string; reason: string; is_extension: boolean; granted_at: string };
export type CreditHold = { id: string; pharmacy_id: string; status: string; reason: string; notes: string | null; effective_at: string; released_at: string | null };

export type PurchaseOrderStatus = "draft" | "submitted" | "approved" | "partially_received" | "received" | "cancelled";
export type PurchaseOrderLine = { id: string; product_id: string; product_code: string; product_name: string; ordered_quantity: number; received_quantity: number; remaining_quantity: number; unit_cost: string; line_subtotal: string; created_at: string };
export type PurchaseReceiptLine = { id: string; purchase_order_line_id: string; product_id: string; batch_id: string; quantity: number; created_at: string };
export type PurchaseReceipt = { id: string; receipt_number: string; purchase_order_id: string; supplier_id: string; warehouse_id: string; location_id: string; received_date: string; supplier_document_reference: string | null; idempotency_key: string; received_by: string; created_at: string; lines: PurchaseReceiptLine[] };
export type PurchaseOrder = { id: string; tenant_id: string; po_number: string; supplier_id: string; supplier_code: string; supplier_name: string; status: PurchaseOrderStatus; currency_code: string; subtotal: string; expected_delivery_date: string | null; supplier_reference: string | null; internal_note: string | null; created_by: string; approved_by: string | null; submitted_at: string | null; approved_at: string | null; cancelled_at: string | null; created_at: string; updated_at: string; lines: PurchaseOrderLine[]; receipts: PurchaseReceipt[] };
