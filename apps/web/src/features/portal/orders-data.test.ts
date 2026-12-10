import { describe, expect, it } from 'vitest';

import { PORTAL_ORDERS } from './demo-orders';
import {
  type PortalOrder,
  STAGES,
  needsReceiptConfirmation,
  orderTotal,
  shortfall,
  stageIndex,
  stageOf,
} from './orders-data';

const order = (over: Partial<PortalOrder> = {}): PortalOrder => ({
  id: 'o',
  orderNumber: 'ORD-2026-000001',
  placedAt: '2026-12-09T08:00:00Z',
  status: 'confirmed',
  deliveryNumber: null,
  plannedDate: null,
  receivedBy: null,
  lines: [
    {
      productName: 'Amoxicilline 500 mg',
      ordered: 90,
      shipped: null,
      received: null,
      unitPrice: 1840,
    },
  ],
  ...over,
});

describe('the stages a pharmacist tracks', () => {
  it('collapses warehouse words into the four that matter', () => {
    // "ready" and "partially_fulfilled" mean nothing to a pharmacist; both
    // are "being prepared" until something leaves the depot.
    expect(stageOf('ready')).toBe('preparing');
    expect(stageOf('partially_fulfilled')).toBe('preparing');
    expect(stageOf('preparing')).toBe('preparing');
    expect(stageOf('submitted')).toBe('placed');
    expect(stageOf('confirmed')).toBe('placed');
    expect(stageOf('dispatched')).toBe('on_the_way');
    expect(stageOf('delivered')).toBe('delivered');
  });

  it('gives a cancelled order no stage at all rather than a false one', () => {
    expect(stageOf('cancelled')).toBe(null);
    expect(stageIndex('cancelled')).toBe(-1);
  });

  it('advances the index through the four stages in order', () => {
    expect(STAGES).toHaveLength(4);
    expect(stageIndex('confirmed')).toBe(0);
    expect(stageIndex('preparing')).toBe(1);
    expect(stageIndex('dispatched')).toBe(2);
    expect(stageIndex('delivered')).toBe(3);
  });
});

describe('the money', () => {
  it('bills what was ordered before anything is picked', () => {
    expect(orderTotal(order())).toBe(165600);
  });

  it('bills what shipped once it is picked', () => {
    const picked = order({
      lines: [{ productName: 'x', ordered: 90, shipped: 60, received: null, unitPrice: 1840 }],
    });
    expect(orderTotal(picked)).toBe(110400);
  });

  it('bills what was received once it has been counted at the door', () => {
    const counted = order({
      lines: [{ productName: 'x', ordered: 90, shipped: 90, received: 79, unitPrice: 1840 }],
    });
    expect(orderTotal(counted)).toBe(145360);
  });
});

describe('shortfalls', () => {
  it('keeps the depot problem and the delivery problem apart', () => {
    // A pharmacist chasing a short delivery should not be told about a
    // separate shortfall from picking, and the reverse.
    const both = order({
      lines: [{ productName: 'a', ordered: 100, shipped: 80, received: 75, unitPrice: 10 }],
    });
    expect(shortfall(both)).toEqual({ notShipped: 20, notReceived: 5 });
  });

  it('reports nothing before anything has been picked', () => {
    expect(shortfall(order())).toEqual({ notShipped: 0, notReceived: 0 });
  });

  it('does not report a negative shortfall if more arrived than was picked', () => {
    const odd = order({
      lines: [{ productName: 'a', ordered: 10, shipped: 10, received: 12, unitPrice: 10 }],
    });
    expect(shortfall(odd).notReceived).toBe(0);
  });
});

describe('confirming receipt', () => {
  it('is asked for on a dispatched order nobody has signed for', () => {
    expect(needsReceiptConfirmation(order({ status: 'dispatched' }))).toBe(true);
  });

  it('is not asked for once somebody has signed', () => {
    expect(
      needsReceiptConfirmation(order({ status: 'dispatched', receivedBy: 'Dr. Ait Saada' })),
    ).toBe(false);
  });

  it('is not asked for on an order still in the depot', () => {
    expect(needsReceiptConfirmation(order({ status: 'preparing' }))).toBe(false);
  });
});

describe('the demo orders', () => {
  it('cover every stage the progress bar can show', () => {
    const stages = new Set(PORTAL_ORDERS.map((item) => stageOf(item.status)));
    expect(stages).toEqual(new Set(['placed', 'preparing', 'on_the_way', 'delivered']));
  });

  it('include a short delivery and one waiting to be confirmed', () => {
    expect(PORTAL_ORDERS.some((item) => shortfall(item).notReceived > 0)).toBe(true);
    expect(PORTAL_ORDERS.some(needsReceiptConfirmation)).toBe(true);
  });
});
