import { describe, expect, it } from 'vitest';

import {
  type DeskDelivery,
  type DeskOrder,
  canFillInFull,
  isFinished,
  nextStep,
  orderAge,
  shortLines,
  sortQueue,
} from './desk-data';

const NOW = Date.UTC(2026, 11, 10, 12);

function line(over: Partial<DeskOrder['lines'][number]> = {}) {
  return {
    id: 'l1',
    productId: 'p1',
    productCode: 'SAI-AMX-500',
    productName: 'Amoxicilline 500 mg',
    requested: 120,
    available: 240,
    unitPrice: 744,
    lineTotal: 89280,
    ...over,
  };
}

function order(over: Partial<DeskOrder> = {}): DeskOrder {
  return {
    id: 'o1',
    orderNumber: 'ORD-2026-000001',
    pharmacyId: 'ph1',
    pharmacyCode: 'PH-0442',
    pharmacyName: 'Pharmacie El Nour',
    status: 'submitted',
    allocation: 'unallocated',
    currency: 'DZD',
    subtotal: 89280,
    grandTotal: 89280,
    customerReference: null,
    createdAt: new Date(NOW - 3_600_000).toISOString(),
    submittedAt: new Date(NOW - 3_600_000).toISOString(),
    confirmedAt: null,
    lines: [line()],
    reservationCount: 0,
    ...over,
  };
}

function delivery(over: Partial<DeskDelivery> = {}): DeskDelivery {
  return {
    id: 'd1',
    deliveryNumber: 'DEL-2026-000001',
    orderId: 'o1',
    status: 'planned',
    plannedDate: null,
    vehicleId: 'v1',
    vehicleCode: 'ALG-01',
    ...over,
  };
}

describe('the one thing to do next', () => {
  it('confirms an order the pharmacy has just placed', () => {
    expect(nextStep(order(), null)?.verb).toBe('confirm');
  });

  it('allocates before picking, because a picker needs reserved stock', () => {
    const confirmed = order({ status: 'confirmed', allocation: 'unallocated' });
    expect(nextStep(confirmed, null)?.verb).toBe('allocate');
  });

  it('picks once the stock is reserved', () => {
    const allocated = order({ status: 'confirmed', allocation: 'allocated', reservationCount: 1 });
    expect(nextStep(allocated, null)?.verb).toBe('fulfill');
  });

  it('asks for a warehouse only when picking', () => {
    const allocated = order({ status: 'confirmed', allocation: 'allocated' });
    expect(nextStep(allocated, null)?.needsWarehouse).toBe(true);
    expect(nextStep(order(), null)?.needsWarehouse).toBe(false);
  });

  it('plans a delivery once it is picked and there is none', () => {
    const picked = order({ status: 'preparing', allocation: 'allocated' });
    expect(nextStep(picked, null)?.verb).toBe('plan_delivery');
  });

  it('follows the delivery once one exists', () => {
    const picked = order({ status: 'preparing', allocation: 'allocated' });
    expect(nextStep(picked, delivery({ status: 'planned' }))?.verb).toBe('ready');
    expect(nextStep(picked, delivery({ status: 'ready' }))?.verb).toBe('dispatch');
    expect(nextStep(picked, delivery({ status: 'ready', vehicleId: null }))?.verb).toBe(
      'assign_vehicle',
    );
    expect(nextStep(picked, delivery({ status: 'dispatched' }))?.verb).toBe('deliver');
  });

  it('offers nothing once the goods are delivered', () => {
    expect(nextStep(order({ status: 'delivered' }), delivery({ status: 'delivered' }))).toBeNull();
  });

  it('offers nothing on a cancelled order', () => {
    expect(nextStep(order({ status: 'cancelled' }), null)).toBeNull();
    expect(isFinished(order({ status: 'cancelled' }))).toBe(true);
  });

  it('ignores a cancelled delivery and goes back to the order', () => {
    // The van came back. The order still has to go out on another one.
    const picked = order({ status: 'preparing', allocation: 'allocated' });
    expect(nextStep(picked, delivery({ status: 'cancelled' }))?.verb).toBe('plan_delivery');
  });
});

describe('what the desk is asked on the telephone', () => {
  it('names the lines that cannot be filled, and by how much', () => {
    const short = order({
      lines: [line({ requested: 300, available: 240 }), line({ id: 'l2', requested: 10 })],
    });
    expect(shortLines(short)).toHaveLength(1);
    expect(shortLines(short)[0].short).toBe(60);
    expect(canFillInFull(short)).toBe(false);
  });

  it('says nothing is short when the depot can fill it', () => {
    expect(shortLines(order())).toEqual([]);
    expect(canFillInFull(order())).toBe(true);
  });

  it('treats an unknown availability as not short, rather than guessing', () => {
    // The list endpoint does not price availability per line. Reading a
    // missing number as zero would report every order as short.
    const unknown = order({ lines: [line({ available: null })] });
    expect(shortLines(unknown)).toEqual([]);
  });
});

describe('the queue', () => {
  it('puts an order it cannot fill above an older one it can', () => {
    const old = order({ id: 'old', submittedAt: new Date(NOW - 20 * 3_600_000).toISOString() });
    const short = order({
      id: 'short',
      submittedAt: new Date(NOW - 3_600_000).toISOString(),
      lines: [line({ requested: 300, available: 240 })],
    });
    expect(sortQueue([old, short]).map((o) => o.id)).toEqual(['short', 'old']);
  });

  it('sinks finished orders below live ones', () => {
    const done = order({ id: 'done', status: 'delivered' });
    const live = order({ id: 'live' });
    expect(sortQueue([done, live]).map((o) => o.id)).toEqual(['live', 'done']);
  });

  it('puts the longest wait first among equals', () => {
    const older = order({ id: 'older', submittedAt: new Date(NOW - 9_000_000).toISOString() });
    const newer = order({ id: 'newer', submittedAt: new Date(NOW - 600_000).toISOString() });
    expect(sortQueue([newer, older]).map((o) => o.id)).toEqual(['older', 'newer']);
  });

  it('counts how long a pharmacy has been waiting', () => {
    expect(orderAge(order(), NOW)).toBe(1);
  });
});
