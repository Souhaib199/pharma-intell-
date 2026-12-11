import { describe, expect, it } from 'vitest';

import {
  addLine,
  creditView,
  lineTotal,
  orderBody,
  orderTotal,
  parseQuantity,
} from './order-entry-data';

const LINE = { productId: 'p1', code: 'A', name: 'A', price: '0.10', quantity: 3 };

describe('order entry', () => {
  it('adds money in centimes, not floats', () => {
    expect(lineTotal(LINE)).toBe('0.30');
    expect(orderTotal([LINE, { ...LINE, productId: 'p2', price: '0.20', quantity: 1 }])).toBe(
      '0.50',
    );
    expect(orderTotal([])).toBe('0.00');
  });

  it('raises the quantity when a product is added twice', () => {
    expect(addLine([LINE], { ...LINE, quantity: 2 })).toEqual([{ ...LINE, quantity: 5 }]);
  });

  it('takes only whole positive boxes', () => {
    expect(parseQuantity('12')).toBe(12);
    expect(parseQuantity('0')).toBeNull();
    expect(parseQuantity('1.5')).toBeNull();
    expect(parseQuantity('')).toBeNull();
  });

  it('warns past the limit and stays quiet without one', () => {
    const position = {
      pharmacy_id: 'x',
      credit_limit: '1000.00',
      exposure: '800.00',
      on_hold: false,
    };
    expect(creditView(position, '300.00')).toMatchObject({ after: '1100.00', overBy: '100.00' });
    expect(creditView(position, '200.00').overBy).toBeNull();
    expect(creditView({ ...position, credit_limit: null }, '9999.00').overBy).toBeNull();
  });

  it('sends a blank reference as none', () => {
    expect(orderBody('ph', [LINE], '  ')).toEqual({
      pharmacy_id: 'ph',
      customer_reference: null,
      lines: [{ product_id: 'p1', quantity: 3 }],
    });
  });
});
