import type {
  AllocationStatus,
  DeliveryStatus,
  DeskDelivery,
  DeskOrder,
  OrderLine,
  OrderStatus,
} from './desk-data';

/** Order and delivery payloads, in the shape the server sends them. */

type ApiOrderLine = {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  requested_quantity: number;
  unit_price: string | number;
  line_subtotal: string | number;
  available_quantity?: number | null;
};

export type ApiOrder = {
  id: string;
  pharmacy_id: string;
  pharmacy_code: string;
  pharmacy_name: string;
  order_number: string;
  status: string;
  allocation_status: string;
  currency_code: string;
  subtotal: string | number;
  grand_total: string | number;
  customer_reference: string | null;
  created_at: string;
  submitted_at: string | null;
  confirmed_at: string | null;
  lines: ApiOrderLine[];
  reservations?: unknown[];
};

export type ApiOrderPage = { items: ApiOrder[]; page: number; page_size: number; total: number };

export type ApiDelivery = {
  id: string;
  delivery_number: string;
  order_id: string | null;
  status: string;
  planned_date: string | null;
  vehicle_id: string | null;
  vehicle_code: string | null;
};

export type ApiDeliveryPage = { items: ApiDelivery[]; total: number };

const ORDER_STATUSES: OrderStatus[] = [
  'draft',
  'submitted',
  'confirmed',
  'preparing',
  'partially_fulfilled',
  'ready',
  'dispatched',
  'delivered',
  'cancelled',
];
const ALLOCATIONS: AllocationStatus[] = ['unallocated', 'partially_allocated', 'allocated'];
const DELIVERY_STATUSES: DeliveryStatus[] = [
  'planned',
  'ready',
  'dispatched',
  'delivered',
  'cancelled',
];

function oneOf<T extends string>(allowed: T[], value: string, fallback: T): T {
  return (allowed as string[]).includes(value) ? (value as T) : fallback;
}

function num(value: string | number | null | undefined): number {
  if (value === null || value === undefined) return 0;
  const parsed = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function toLine(raw: ApiOrderLine): OrderLine {
  return {
    id: raw.id,
    productId: raw.product_id,
    productCode: raw.product_code,
    productName: raw.product_name,
    requested: raw.requested_quantity,
    // Absent means not asked for, which is different from zero in stock.
    available: raw.available_quantity ?? null,
    unitPrice: num(raw.unit_price),
    lineTotal: num(raw.line_subtotal),
  };
}

export function toDeskOrder(raw: ApiOrder): DeskOrder {
  return {
    id: raw.id,
    orderNumber: raw.order_number,
    pharmacyId: raw.pharmacy_id,
    pharmacyCode: raw.pharmacy_code,
    pharmacyName: raw.pharmacy_name,
    // An unknown status is treated as submitted: the desk is shown the
    // earliest step rather than told the order is finished.
    status: oneOf(ORDER_STATUSES, raw.status, 'submitted'),
    allocation: oneOf(ALLOCATIONS, raw.allocation_status, 'unallocated'),
    currency: raw.currency_code,
    subtotal: num(raw.subtotal),
    grandTotal: num(raw.grand_total),
    customerReference: raw.customer_reference,
    createdAt: raw.created_at,
    submittedAt: raw.submitted_at,
    confirmedAt: raw.confirmed_at,
    lines: raw.lines.map(toLine),
    reservationCount: raw.reservations?.length ?? 0,
  };
}

export function toDeskDelivery(raw: ApiDelivery): DeskDelivery {
  return {
    id: raw.id,
    deliveryNumber: raw.delivery_number,
    orderId: raw.order_id,
    status: oneOf(DELIVERY_STATUSES, raw.status, 'planned'),
    plannedDate: raw.planned_date,
    vehicleId: raw.vehicle_id,
    vehicleCode: raw.vehicle_code,
  };
}
