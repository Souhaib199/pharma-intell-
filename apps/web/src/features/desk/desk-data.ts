/**
 * The order desk: one order, and the one thing to do with it next.
 *
 * An order moves through seven server calls between a pharmacy placing it
 * and a signature at the door. Showing seven buttons and letting the desk
 * work out which applies is how orders get allocated twice and dispatched
 * before they are picked. The chain is fixed, so the screen offers the
 * next link in it and nothing else.
 *
 * The verdict is derived from the order's own status and its delivery, not
 * remembered in the browser: another person on another telephone may have
 * moved it since this page loaded.
 */

export type OrderStatus =
  | 'draft'
  | 'submitted'
  | 'confirmed'
  | 'preparing'
  | 'partially_fulfilled'
  | 'ready'
  | 'dispatched'
  | 'delivered'
  | 'cancelled';

export type AllocationStatus = 'unallocated' | 'partially_allocated' | 'allocated';

export type DeliveryStatus = 'planned' | 'ready' | 'dispatched' | 'delivered' | 'cancelled';

export type OrderLine = {
  id: string;
  productId: string;
  productCode: string;
  productName: string;
  requested: number;
  /** What the depot can actually pick right now. Null when not asked for. */
  available: number | null;
  unitPrice: number;
  lineTotal: number;
};

export type DeskOrder = {
  id: string;
  orderNumber: string;
  pharmacyId: string;
  pharmacyCode: string;
  pharmacyName: string;
  status: OrderStatus;
  allocation: AllocationStatus;
  currency: string;
  subtotal: number;
  grandTotal: number;
  customerReference: string | null;
  createdAt: string;
  submittedAt: string | null;
  confirmedAt: string | null;
  lines: OrderLine[];
  reservationCount: number;
};

export type DeskDelivery = {
  id: string;
  deliveryNumber: string;
  orderId: string | null;
  status: DeliveryStatus;
  plannedDate: string | null;
  /** Dispatch is refused without one, so the desk has to be told. */
  vehicleId: string | null;
  vehicleCode: string | null;
};

/** Every action the desk can take, in the order they happen. */
export type DeskVerb =
  | 'confirm'
  | 'allocate'
  | 'fulfill'
  | 'plan_delivery'
  | 'ready'
  | 'assign_vehicle'
  | 'dispatch'
  | 'deliver';

export type NextStep = {
  verb: DeskVerb;
  /** Translation key for the button. */
  label: string;
  /** Why this is the next thing, in one line, for someone learning the job. */
  hint: string;
  /** Picking needs a warehouse; the rest need nothing chosen. */
  needsWarehouse: boolean;
  /** Dispatching needs a van, and which one is a real decision. */
  needsVehicle: boolean;
};

function step(label: string, hint: string, needs: Partial<Omit<NextStep, 'verb'>> = {}) {
  return { label, hint, needsWarehouse: false, needsVehicle: false, ...needs };
}

const STEP: Record<DeskVerb, Omit<NextStep, 'verb'>> = {
  confirm: step('desk.verb_confirm', 'desk.hint_confirm'),
  allocate: step('desk.verb_allocate', 'desk.hint_allocate'),
  fulfill: step('desk.verb_fulfill', 'desk.hint_fulfill', { needsWarehouse: true }),
  plan_delivery: step('desk.verb_plan_delivery', 'desk.hint_plan_delivery'),
  ready: step('desk.verb_ready', 'desk.hint_ready'),
  assign_vehicle: step('desk.verb_assign_vehicle', 'desk.hint_assign_vehicle', {
    needsVehicle: true,
  }),
  dispatch: step('desk.verb_dispatch', 'desk.hint_dispatch'),
  deliver: step('desk.verb_deliver', 'desk.hint_deliver'),
};

const FINISHED: OrderStatus[] = ['delivered', 'cancelled'];

export function isFinished(order: DeskOrder): boolean {
  return FINISHED.includes(order.status);
}

/**
 * What to do with this order now, or null when there is nothing to do.
 *
 * The delivery leads once one exists, because from that point the order's
 * own status is a reflection of it rather than the other way round.
 */
export function nextStep(order: DeskOrder, delivery: DeskDelivery | null): NextStep | null {
  if (isFinished(order)) return null;

  if (delivery && delivery.status !== 'cancelled') {
    if (delivery.status === 'planned') return { verb: 'ready', ...STEP.ready };
    if (delivery.status === 'ready') {
      // The server refuses a dispatch with no van, and which van it goes on
      // is a real decision somebody makes, not a default.
      if (!delivery.vehicleId) return { verb: 'assign_vehicle', ...STEP.assign_vehicle };
      return { verb: 'dispatch', ...STEP.dispatch };
    }
    if (delivery.status === 'dispatched') return { verb: 'deliver', ...STEP.deliver };
    return null;
  }

  if (order.status === 'submitted') return { verb: 'confirm', ...STEP.confirm };
  // Allocation is what turns a confirmed order into reserved stock. Until
  // it has happened there is nothing for a picker to pick.
  if (order.allocation !== 'allocated') return { verb: 'allocate', ...STEP.allocate };
  if (order.status === 'confirmed') return { verb: 'fulfill', ...STEP.fulfill };
  // Picked, and no delivery yet: it needs loading onto something.
  return { verb: 'plan_delivery', ...STEP.plan_delivery };
}

/**
 * Lines the depot cannot currently fill, and by how much.
 *
 * This is the first thing the desk is asked on the telephone, so it is
 * computed rather than left for someone to work out from two columns.
 */
export function shortLines(order: DeskOrder): { line: OrderLine; short: number }[] {
  return order.lines
    .filter((line) => line.available !== null && line.available < line.requested)
    .map((line) => ({ line, short: line.requested - (line.available ?? 0) }));
}

export function canFillInFull(order: DeskOrder): boolean {
  return shortLines(order).length === 0;
}

/**
 * Oldest waiting first, and anything that cannot be filled to the top.
 *
 * A short order is a telephone call the desk has not made yet; everything
 * else is work in a queue.
 */
export function sortQueue(orders: DeskOrder[]): DeskOrder[] {
  return [...orders].sort((a, b) => {
    const short = Number(!canFillInFull(b)) - Number(!canFillInFull(a));
    if (short !== 0) return short;
    const finished = Number(isFinished(a)) - Number(isFinished(b));
    if (finished !== 0) return finished;
    return (a.submittedAt ?? a.createdAt).localeCompare(b.submittedAt ?? b.createdAt);
  });
}

export function orderAge(order: DeskOrder, now: number): number {
  const placed = new Date(order.submittedAt ?? order.createdAt).getTime();
  return Math.max(0, Math.floor((now - placed) / 3_600_000));
}
