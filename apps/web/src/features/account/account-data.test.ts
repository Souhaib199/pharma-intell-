import { describe, expect, it } from 'vitest';

import { ApiError } from '../../lib/api/client';
import {
  EMPTY_PASSWORD,
  accountErrorMessage,
  cleanCode,
  groupSecret,
  passwordProblem,
} from './account-data';

const t = ((key: string) => key) as never;

describe('passwordProblem', () => {
  const good = {
    current: 'old-passphrase-1',
    next: 'a-new-passphrase',
    repeat: 'a-new-passphrase',
  };

  it('lets a complete, matching, long enough change through', () => {
    expect(passwordProblem(good)).toBeNull();
  });

  it('names the first thing in the way', () => {
    expect(passwordProblem(EMPTY_PASSWORD)).toBe('account.password_fill');
    expect(passwordProblem({ ...good, next: 'short', repeat: 'short' })).toBe(
      'account.password_short',
    );
    expect(passwordProblem({ ...good, repeat: 'a-new-passphrasE' })).toBe(
      'account.password_mismatch',
    );
    expect(passwordProblem({ current: good.next, next: good.next, repeat: good.next })).toBe(
      'account.password_same',
    );
  });
});

describe('codes and secrets', () => {
  it('groups a secret in fours and ignores spacing', () => {
    expect(groupSecret('ABCDEFGHIJ')).toBe('ABCD EFGH IJ');
    expect(groupSecret('AB CD EF')).toBe('ABCD EF');
  });

  it('drops the spaces an app shows inside a code', () => {
    expect(cleanCode(' 123 456 ')).toBe('123456');
  });
});

describe('accountErrorMessage', () => {
  it('translates the codes this page can meet', () => {
    expect(accountErrorMessage(new ApiError(400, 'x', 'wrong_password'), t)).toBe(
      'account.error_wrong_password',
    );
    expect(accountErrorMessage(new ApiError(503, 'x', 'mfa_unavailable'), t)).toBe(
      'account.mfa_unavailable',
    );
  });

  it('falls back to the server message for anything else', () => {
    expect(accountErrorMessage(new ApiError(500, 'Boom', 'internal'), t)).toBe('Boom');
  });
});
