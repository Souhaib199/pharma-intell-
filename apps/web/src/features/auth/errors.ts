import type { TFunction } from 'i18next';

import { ApiError } from '../../lib/api/client';

/**
 * What to show a person when signing in fails.
 *
 * The server's own message is English, because it has no idea who is reading
 * it. The codes beside it are stable, so the ones a person can actually meet
 * at the door are translated here and the message is kept only as the fallback
 * for something unforeseen — an English sentence is better than no reason.
 */
const TRANSLATED: Record<string, string> = {
  invalid_credentials: 'auth.error_invalid_credentials',
  too_many_attempts: 'auth.error_too_many_attempts',
  network_unreachable: 'auth.unreachable',
  csrf_failed: 'auth.error_session_stale',
  mfa_required: 'auth.mfa_prompt',
  mfa_invalid: 'auth.error_mfa_invalid',
  mfa_unavailable: 'auth.error_mfa_unavailable',
};

export function signInErrorMessage(error: unknown, t: TFunction): string {
  if (!(error instanceof ApiError)) return t('auth.unreachable');
  const key = TRANSLATED[error.code];
  if (key) return t(key);
  return error.message || t('auth.unreachable');
}
