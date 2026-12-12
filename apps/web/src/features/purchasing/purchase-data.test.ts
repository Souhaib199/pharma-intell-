import { describe, expect, it } from 'vitest';

import {
  type ApiPurchaseOrder,
  type Delivery,
  arrivalLines,
  deliveryBody,
  deliveryProblem,
  draftProblem,
  draftTotal,
  nextSteps,
  orderBody,
  parseCost,
  parseUnits,
  stageOf,
  updateBody,
  waitsOnSomeoneElse,
} from './purchase-data';

function order(overrides: Partial<ApiPurchaseOrder> = {}): ApiPurchaseOrder {
  return {
    id: 'po-1',
    po_number: 'PO-1',
    supplier_id: 'sup-1',
    supplier_code: 'S1',
    supplier_name: 'Supplier',
    status: 'draft',
    currency_code: 'DZD',
    subtotal: '1000.00',
    expected_delivery_date: null,
    supplier_reference: null,
    internal_note: null,
    created_by: 'raiser',
    approved_by: null,
    created_at: '2026-12-12T10:00:00Z',
    lines: [
      {
        id: 'l1',
        product_id: 'p1',
        product_code: 'P1',
        product_name: 'One',
        ordered_quantity: 10,
        received_quantity: 4,
        remaining_quantity: 6,
        unit_cost: '100.00',
        line_subtotal: '1000.00',
      },
      {
        id: 'l2',
        product_id: 'p2',
        product_code: 'P2',
        product_name: 'Two',
        ordered_quantity: 5,
        received_quantity: 5,
        remaining_quantity: 0,
        unit_cost: '10.00',
        line_subtotal: '50.00',
      },
    ],
    receipts: [],
    ...overrides,
  };
}

const owner = { me: 'owner', manage: true, approve: true, remove: true };
const raiser = { me: 'raiser', manage: true, approve: true, remove: false };

describe('stages', () => {
  it('groups the six statuses into four stages', () => {
    expect(stageOf('draft')).toBe('draft');
    expect(stageOf('submitted')).toBe('waiting');
    expect(stageOf('approved')).toBe('to_receive');
    expect(stageOf('partially_received')).toBe('to_receive');
    expect(stageOf('received')).toBe('done');
    expect(stageOf('cancelled')).toBe('done');
  });
});

describe('what each person can do next', () => {
  it('never offers approval to whoever raised the order', () => {
    const waiting = order({ status: 'submitted' });
    expect(nextSteps(waiting, raiser)).not.toContain('approve');
    expect(waitsOnSomeoneElse(waiting, 'raiser')).toBe(true);
    expect(nextSteps(waiting, owner)).toContain('approve');
    expect(waitsOnSomeoneElse(waiting, 'owner')).toBe(false);
  });

  it('offers editing, sending and deleting only on drafts', () => {
    expect(nextSteps(order(), owner)).toEqual(['edit', 'submit', 'cancel', 'delete']);
    expect(nextSteps(order(), raiser)).toEqual(['edit', 'submit', 'cancel']);
  });

  it('stops cancelling once anything has been received', () => {
    const part = order({
      status: 'partially_received',
      receipts: [
        {
          id: 'r',
          receipt_number: 'RCV-1',
          received_date: '2026-12-12',
          supplier_document_reference: null,
          created_at: '2026-12-12T10:00:00Z',
        },
      ],
    });
    expect(nextSteps(part, owner)).toEqual(['receive']);
    expect(nextSteps(order({ status: 'received' }), owner)).toEqual([]);
  });

  it('gives a reader nothing to press', () => {
    const reader = { me: 'x', manage: false, approve: false, remove: false };
    expect(nextSteps(order({ status: 'approved' }), reader)).toEqual([]);
  });
});

describe('typing an order', () => {
  it('reads whole units and costs the way they are written', () => {
    expect(parseUnits('12')).toBe(12);
    expect(parseUnits('1 200')).toBe(1200);
    expect(parseUnits('0')).toBeNull();
    expect(parseUnits('1.5')).toBeNull();
    expect(parseCost('1 250,5')).toBe('1250.50');
    expect(parseCost('99.999')).toBeNull();
    expect(parseCost('0')).toBeNull();
    expect(parseCost('abc')).toBeNull();
  });

  it('adds up only the lines that are filled in properly, in centimes', () => {
    const lines = [
      { productId: 'a', productCode: 'A', productName: 'A', quantity: '3', unitCost: '0.10' },
      { productId: 'b', productCode: 'B', productName: 'B', quantity: '2', unitCost: '0.20' },
      { productId: 'c', productCode: 'C', productName: 'C', quantity: 'x', unitCost: '5' },
    ];
    expect(draftTotal(lines)).toBe('0.70');
  });

  it('says what is missing before anything is sent', () => {
    const empty = { supplierId: '', expectedDate: '', supplierReference: '', note: '', lines: [] };
    expect(draftProblem(empty)).toBe('no_supplier');
    expect(draftProblem({ ...empty, supplierId: 's' })).toBe('no_lines');
    const line = {
      productId: 'a',
      productCode: 'A',
      productName: 'A',
      quantity: '',
      unitCost: '1',
    };
    expect(draftProblem({ ...empty, supplierId: 's', lines: [line] })).toBe('bad_line');
    expect(draftProblem({ ...empty, supplierId: 's', lines: [{ ...line, quantity: '2' }] })).toBe(
      null,
    );
  });

  it('builds the bodies the server takes, keeping the supplier out of an edit', () => {
    const draft = {
      supplierId: 's',
      expectedDate: '2026-12-20',
      supplierReference: ' Q-7 ',
      note: '',
      lines: [
        { productId: 'a', productCode: 'A', productName: 'A', quantity: '4', unitCost: '12,5' },
      ],
    };
    expect(orderBody(draft)).toEqual({
      supplier_id: 's',
      expected_delivery_date: '2026-12-20',
      supplier_reference: 'Q-7',
      internal_note: null,
      lines: [{ product_id: 'a', quantity: 4, unit_cost: '12.50' }],
    });
    expect(updateBody(draft)).not.toHaveProperty('supplier_id');
  });
});

describe('receiving a delivery', () => {
  const today = '2026-12-12';
  const approved = order({ status: 'partially_received' });

  function delivery(overrides: Partial<Delivery> = {}): Delivery {
    return {
      warehouseId: 'w',
      locationId: 'loc',
      receivedDate: today,
      documentReference: ' BL-9 ',
      lines: arrivalLines(approved).map((line) => ({
        ...line,
        batchNumber: 'LOT-1',
        expiryDate: '2028-01-31',
      })),
      ...overrides,
    };
  }

  it('starts from what is still owed and skips finished lines', () => {
    expect(arrivalLines(approved)).toEqual([
      { lineId: 'l1', quantity: '6', batchNumber: '', expiryDate: '', manufactureDate: '' },
    ]);
  });

  it('refuses a delivery the server would refuse', () => {
    expect(deliveryProblem(delivery({ locationId: '' }), approved, today)).toBe('no_location');
    const line = delivery().lines[0];
    const withLine = (patch: object) => delivery({ lines: [{ ...line, ...patch }] });
    expect(deliveryProblem(withLine({ quantity: '7' }), approved, today)).toBe('too_many');
    expect(deliveryProblem(withLine({ batchNumber: ' ' }), approved, today)).toBe('no_batch');
    expect(deliveryProblem(withLine({ expiryDate: '' }), approved, today)).toBe('no_expiry');
    expect(deliveryProblem(withLine({ expiryDate: today }), approved, today)).toBe('expired');
    expect(deliveryProblem(withLine({ manufactureDate: '2029-01-01' }), approved, today)).toBe(
      'made_after_expiry',
    );
    expect(deliveryProblem(withLine({ quantity: '' }), approved, today)).toBe('nothing_arrived');
    expect(deliveryProblem(delivery(), approved, today)).toBeNull();
  });

  it('sends only the products that came, with their lot and expiry', () => {
    expect(deliveryBody(delivery(), 'key-12345678')).toEqual({
      warehouse_id: 'w',
      location_id: 'loc',
      received_date: today,
      supplier_document_reference: 'BL-9',
      idempotency_key: 'key-12345678',
      lines: [
        {
          purchase_order_line_id: 'l1',
          quantity: 6,
          batch_number: 'LOT-1',
          expiry_date: '2028-01-31',
          manufacture_date: null,
        },
      ],
    });
  });
});
