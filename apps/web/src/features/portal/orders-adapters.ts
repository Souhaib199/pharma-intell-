import type { OrderLine, OrderStatus, PortalOrder } from './orders-data';

/** Portal order payloads, in the shape the server sends them. */
export type ApiPortalOrder = {
  id: string;
  order_number: string;
  status: string;
  currency_code: string;
  subtotal: string | number;
  grand_total: string | number;
  customer_reference: string | null;
  created_at: string;
  submitted_at: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  lines: {
    order_line_id: string;
    product_id: string;
    product_code: string;
    product_name: string;
    quantity: number;
    unit_price: string | number;
    line_total: string | number;
    shipped: number | null;
    received: number | null;
  }[];
  timeline: { key: string; label: string; occurred_at: string }[];
};

export type ApiPortalOrderPage = {
  items: ApiPortalOrder[];
  page: number;
  page_size: number;
  total: number;
};

const STATUSES: OrderStatus[] = [
  'submitted',
  'confirmed',
  'preparing',
  'partially_fulfilled',
  'ready',
  'dispatched',
  'delivered',
  'cancelled',
];

function num(value: string | number | null | undefined): number {
  if (value === null || value === undefined) return 0;
  const parsed = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function toLine(raw: ApiPortalOrder['lines'][number]): OrderLine {
  return {
    productName: raw.product_name,
    ordered: raw.quantity,
    // Null until picked, and null until signed for. The screen shows a
    // dash rather than a zero, because "none yet" and "none arrived" are
    // different things to a pharmacist.
    shipped: raw.shipped,
    received: raw.received,
    unitPrice: num(raw.unit_price),
  };
}

export function toPortalOrder(raw: ApiPortalOrder): PortalOrder {
  const delivered = raw.timeline.find((event) => event.key === 'delivered');
  const dispatched = raw.timeline.find((event) => event.key === 'dispatched');
  return {
    id: raw.id,
    orderNumber: raw.order_number,
    placedAt: raw.submitted_at ?? raw.created_at,
    status: (STATUSES as string[]).includes(raw.status) ? (raw.status as OrderStatus) : 'submitted',
    lines: raw.lines.map(toLine),
    // The portal order payload does not carry the delivery note number
    // yet; the timeline is what the pharmacy has to go on.
    deliveryNumber: null,
    plannedDate: (dispatched ?? delivered)?.occurred_at ?? null,
    receivedBy: null,
  };
}
