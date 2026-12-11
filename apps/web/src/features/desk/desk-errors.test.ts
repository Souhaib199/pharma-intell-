// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';

import i18n from '../../lib/i18n';
import { ApiError } from '../../lib/api/client';
import { deskErrorMessage } from './desk-errors';

const t = i18n.getFixedT('en');

describe('desk refusals', () => {
  it('puts the ones the desk meets in words, and keeps the rest as sent', () => {
    expect(
      deskErrorMessage(
        new ApiError(409, 'A current price is required for every order product.', 'conflict'),
        t,
      ),
    ).toBe(t('desk.error_unpriced'));
    expect(
      deskErrorMessage(
        new ApiError(409, 'x', 'invoice_buyer_ids_missing', 'r', { missing: ['RC'] }),
        t,
      ),
    ).toBe(t('desk.error_buyer_ids', { numbers: 'RC' }));
    expect(
      deskErrorMessage(new ApiError(409, 'Only draft invoices can be issued.', 'conflict'), t),
    ).toBe('Only draft invoices can be issued.');
  });
});
