import type { TFunction } from 'i18next';

import { ApiError } from '../../lib/api/client';
import { PASSWORD_MIN_LENGTH } from '../admin/admin-data';
import { signInErrorMessage } from '../auth/errors';

export type MfaStatus = {
  /** False until the server holds a key to protect the secrets with. */
  available: boolean;
  enabled: boolean;
  /** Their roles approve spending, move money, release stock or hand out access. */
  required: boolean;
  recovery_codes_left: number;
};

export type MfaEnrolment = {
  secret: string;
  otpauth_uri: string;
  recovery_codes: string[];
};

export type PasswordDraft = { current: string; next: string; repeat: string };
export const EMPTY_PASSWORD: PasswordDraft = { current: '', next: '', repeat: '' };

/**
 * What stops the form from going, as a translation key, or null when it can.
 *
 * Checked here so the person hears about a short or mistyped password before
 * the round trip; the server still enforces its own policy.
 */
export function passwordProblem(draft: PasswordDraft): string | null {
  if (!draft.current || !draft.next) return 'account.password_fill';
  if (draft.next.length < PASSWORD_MIN_LENGTH) return 'account.password_short';
  if (draft.next !== draft.repeat) return 'account.password_mismatch';
  if (draft.next === draft.current) return 'account.password_same';
  return null;
}

/** Groups of four, which is how people copy a secret into an app by hand. */
export function groupSecret(secret: string): string {
  return (secret.replace(/\s+/g, '').match(/.{1,4}/g) ?? []).join(' ');
}

/** Spaces typed between digits, as the app shows them, are not part of the code. */
export function cleanCode(code: string): string {
  return code.replace(/\s+/g, '');
}

const ACCOUNT_ERRORS: Record<string, string> = {
  wrong_password: 'account.error_wrong_password',
  mfa_invalid: 'account.error_mfa_invalid',
  mfa_unavailable: 'account.mfa_unavailable',
  mfa_required_by_role: 'account.mfa_required_note',
  validation_error: 'account.password_short',
};

export function accountErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    const key = ACCOUNT_ERRORS[error.code];
    if (key) return t(key, { count: PASSWORD_MIN_LENGTH });
  }
  return signInErrorMessage(error, t);
}
