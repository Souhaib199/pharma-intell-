import type { TFunction } from 'i18next';

import { ApiError } from '../../lib/api/client';
import { signInErrorMessage } from '../auth/errors';

/**
 * The refusals ordering meets, in the reader's language. Anything else
 * falls back to the server's own sentence, which is English but names the
 * reason.
 */
export function purchasingErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    if (error.code === 'purchase_order_self_approval') return t('purchasing.error_self_approval');
    if (error.message === 'Every product must be linked to the selected supplier.') {
      return t('purchasing.error_not_linked');
    }
  }
  return signInErrorMessage(error, t);
}
