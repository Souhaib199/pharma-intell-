import type { TFunction } from 'i18next';
import { describe, expect, it } from 'vitest';

import {
  type ApiIdentity,
  type ApiTenant,
  type ApiUser,
  IDENTITY_FIELDS,
  capitalInvalid,
  generalDraft,
  generalPatch,
  groupPermissions,
  identityBody,
  identityChanged,
  identityDraft,
  orderUsers,
  permissionLabel,
  roleKeyFor,
  samePermissions,
  userBody,
} from './admin-data';

/**
 * The browser's share of the company, users and roles screens: what it sends
 * and how it orders what it shows. The rules themselves live on the server.
 */

const tenant: ApiTenant = {
  id: 't1',
  slug: 'demo',
  legal_name: 'Demo SARL',
  display_name: 'Demo',
  country_code: 'DZ',
  default_currency_code: 'DZD',
  default_timezone: 'Africa/Algiers',
};

const emptyIdentity = Object.fromEntries(
  IDENTITY_FIELDS.map((field) => [field, null]),
) as ApiIdentity;

describe('generalPatch', () => {
  it('sends nothing when nothing changed', () => {
    expect(generalPatch(tenant, generalDraft(tenant))).toBeNull();
  });

  it('sends only the changed fields, codes in capitals', () => {
    const draft = { ...generalDraft(tenant), displayName: ' New name ', currencyCode: 'eur' };
    expect(generalPatch(tenant, draft)).toEqual({
      display_name: 'New name',
      default_currency_code: 'EUR',
    });
  });

  it('refuses a blank required field', () => {
    expect(generalPatch(tenant, { ...generalDraft(tenant), legalName: '  ' })).toBeNull();
  });
});

describe('identity', () => {
  it('sends empty fields as null so the server clears them', () => {
    const draft = { ...identityDraft(emptyIdentity), tax_id: ' 000000000000000 ', bank_name: '' };
    const body = identityBody(draft);
    expect(body.tax_id).toBe('000000000000000');
    expect(body.bank_name).toBeNull();
    expect(Object.keys(body)).toHaveLength(IDENTITY_FIELDS.length);
  });

  it('sees no change when the capital is the same number written differently', () => {
    const before = { ...emptyIdentity, share_capital: '1000.00' };
    const draft = { ...identityDraft(before), share_capital: '1000' };
    expect(identityChanged(before, draft)).toBe(false);
    expect(identityChanged(before, { ...draft, share_capital: '1000.5' })).toBe(true);
  });

  it('sees clearing a field as a change', () => {
    const before = { ...emptyIdentity, legal_form: 'SARL' };
    expect(identityChanged(before, { ...identityDraft(before), legal_form: '' })).toBe(true);
  });

  it('flags a capital the server would refuse', () => {
    expect(capitalInvalid('')).toBe(false);
    expect(capitalInvalid('1000000.00')).toBe(false);
    expect(capitalInvalid('-5')).toBe(true);
    expect(capitalInvalid('1.234')).toBe(true);
    expect(capitalInvalid('1 000')).toBe(true);
  });
});

describe('users', () => {
  const draft = {
    email: 'a@example.test',
    firstName: 'A',
    lastName: 'B',
    password: 'x'.repeat(12),
  };

  it('builds the body only when every field is usable', () => {
    expect(userBody(draft)).toEqual({
      email: 'a@example.test',
      first_name: 'A',
      last_name: 'B',
      password: 'x'.repeat(12),
    });
    expect(userBody({ ...draft, password: 'x'.repeat(11) })).toBeNull();
    expect(userBody({ ...draft, email: 'no-at-sign' })).toBeNull();
    expect(userBody({ ...draft, lastName: ' ' })).toBeNull();
  });

  it('lists active people first, then by name', () => {
    const user = (id: string, first: string, status: ApiUser['status']): ApiUser => ({
      id,
      email: `${id}@example.test`,
      first_name: first,
      last_name: 'X',
      status,
      created_at: '2026-01-01T00:00:00Z',
    });
    const ordered = orderUsers([
      user('1', 'Zed', 'active'),
      user('2', 'Amel', 'inactive'),
      user('3', 'Bilal', 'active'),
    ]);
    expect(ordered.map((u) => u.id)).toEqual(['3', '1', '2']);
  });
});

describe('roles', () => {
  it('groups permissions by area in a stable order', () => {
    const groups = groupPermissions([
      { code: 'users.manage', description: '' },
      { code: 'orders.read', description: '' },
      { code: 'users.read', description: '' },
    ]);
    expect(groups).toEqual([
      { area: 'orders', codes: ['orders.read'] },
      { area: 'users', codes: ['users.manage', 'users.read'] },
    ]);
  });

  it('shows a code with no translation as itself', () => {
    const t = ((key: string) =>
      ({ 'admin.area_users': 'Users', 'admin.verb_read': 'view' })[key] ?? '') as TFunction;
    expect(permissionLabel('users.read', t)).toBe('Users · view');
    expect(permissionLabel('lab.read', t)).toBe('lab.read');
  });

  it('makes a key the server accepts from a name in any script', () => {
    const pattern = /^[a-z0-9]+(?:_[a-z0-9]+)*$/;
    const now = 1_700_000_000_000;
    expect(roleKeyFor('Équipe dépôt', now)).toBe(`equipe_depot_${now.toString(36)}`);
    expect(roleKeyFor('أمين المخزن', now)).toBe(`role_${now.toString(36)}`);
    const long = roleKeyFor(`${'a'.repeat(59)} b`, now);
    expect(long).toMatch(pattern);
    expect(long.length).toBeLessThanOrEqual(80);
  });

  it('compares permission sets regardless of order', () => {
    expect(samePermissions(['a.read', 'b.read'], ['b.read', 'a.read'])).toBe(true);
    expect(samePermissions(['a.read'], ['a.read', 'b.read'])).toBe(false);
  });
});
