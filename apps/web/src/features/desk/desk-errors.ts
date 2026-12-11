import type { TFunction } from 'i18next';

import { ApiError } from '../../lib/api/client';
import { signInErrorMessage } from '../auth/errors';

/**
 * The refusals the desk actually meets, in the reader's language. Anything
 * else falls back to the server's own sentence, which is English but names
 * the reason.
 */
export function deskErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    if (error.code === 'customer_credit_hold') return t('desk.error_credit_hold');
    if (error.code === 'insufficient_stock') return t('desk.error_insufficient_stock');
    if (error.code === 'invoice_buyer_ids_missing') {
      const missing = (error.details as { missing?: string[] } | undefined)?.missing ?? [];
      return t('desk.error_buyer_ids', { numbers: missing.join(' + ') || 'NIF + RC' });
    }
    if (error.message === 'A current price is required for every order product.') {
      return t('desk.error_unpriced');
    }
  }
  return signInErrorMessage(error, t);
}
