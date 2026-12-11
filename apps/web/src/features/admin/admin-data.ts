/**
 * The house's own administration: the company record, the people who sign
 * in, and what each role lets them do.
 *
 * Nothing here is defaulted. The company's registry numbers in particular are
 * stored exactly as typed: they print on every invoice, and a plausible value
 * filled in by software could belong to a real company.
 */

import type { TFunction } from 'i18next';

import { ApiError } from '../../lib/api/client';
import { signInErrorMessage } from '../auth/errors';

/* ------------------------------------------------------------------ company */

export type ApiTenant = {
  id: string;
  legal_name: string;
  display_name: string;
  slug: string;
  country_code: string;
  default_currency_code: string;
  default_timezone: string;
};

export type GeneralDraft = {
  legalName: string;
  displayName: string;
  countryCode: string;
  currencyCode: string;
  timezone: string;
};

export function generalDraft(tenant: ApiTenant): GeneralDraft {
  return {
    legalName: tenant.legal_name,
    displayName: tenant.display_name,
    countryCode: tenant.country_code,
    currencyCode: tenant.default_currency_code,
    timezone: tenant.default_timezone,
  };
}

/**
 * Only what changed, or null when nothing did or a required name is empty.
 * The server refuses an update that changes nothing, and a blank name.
 */
export function generalPatch(
  before: ApiTenant,
  draft: GeneralDraft,
): Record<string, string> | null {
  const next: Record<string, string> = {
    legal_name: draft.legalName.trim(),
    display_name: draft.displayName.trim(),
    country_code: draft.countryCode.trim().toUpperCase(),
    default_currency_code: draft.currencyCode.trim().toUpperCase(),
    default_timezone: draft.timezone.trim(),
  };
  if (Object.values(next).some((value) => value === '')) return null;
  const patch: Record<string, string> = {};
  for (const [field, value] of Object.entries(next)) {
    if (before[field as keyof ApiTenant] !== value) patch[field] = value;
  }
  return Object.keys(patch).length > 0 ? patch : null;
}

/** What prints about the company on its invoices. Every field may be empty. */
export const IDENTITY_FIELDS = [
  'legal_form',
  'activity_nature',
  'share_capital',
  'register_number',
  'tax_id',
  'statistical_id',
  'taxation_article',
  'postal_address',
  'business_phone',
  'business_fax',
  'business_email',
  'bank_name',
  'bank_account_number',
] as const;

export type IdentityField = (typeof IDENTITY_FIELDS)[number];
export type ApiIdentity = Record<IdentityField, string | null>;
export type IdentityDraft = Record<IdentityField, string>;

/** Read left to right, whatever the interface language. */
export const LTR_IDENTITY_FIELDS: ReadonlySet<IdentityField> = new Set([
  'share_capital',
  'register_number',
  'tax_id',
  'statistical_id',
  'taxation_article',
  'business_phone',
  'business_fax',
  'business_email',
  'bank_account_number',
]);

export function identityDraft(identity: ApiIdentity): IdentityDraft {
  return Object.fromEntries(
    IDENTITY_FIELDS.map((field) => [field, identity[field] ?? '']),
  ) as IdentityDraft;
}

/** The whole form, empty fields sent as null so the server clears them. */
export function identityBody(draft: IdentityDraft): ApiIdentity {
  return Object.fromEntries(
    IDENTITY_FIELDS.map((field) => {
      const value = draft[field].trim();
      return [field, value === '' ? null : value];
    }),
  ) as ApiIdentity;
}

export function identityChanged(before: ApiIdentity, draft: IdentityDraft): boolean {
  const body = identityBody(draft);
  return IDENTITY_FIELDS.some((field) => {
    const was = before[field];
    const now = body[field];
    if (field === 'share_capital' && was !== null && now !== null) {
      return Number(was) !== Number(now);
    }
    return was !== now;
  });
}

/** A capital the server would refuse: not a number, negative, or over two decimals. */
export function capitalInvalid(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed === '') return false;
  return !/^\d+(\.\d{1,2})?$/.test(trimmed);
}

/* -------------------------------------------------------------------- users */

export type UserStatus = 'active' | 'inactive';

export type ApiUser = {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  status: UserStatus;
  created_at: string;
};

export type Page<T> = { items: T[]; page: number; page_size: number; total: number };

export type UserDraft = { email: string; firstName: string; lastName: string; password: string };

export const EMPTY_USER: UserDraft = { email: '', firstName: '', lastName: '', password: '' };

/** The server's rule, repeated so the button can say no before the round trip. */
export const PASSWORD_MIN_LENGTH = 12;

export function userBody(draft: UserDraft) {
  const body = {
    email: draft.email.trim(),
    first_name: draft.firstName.trim(),
    last_name: draft.lastName.trim(),
    password: draft.password,
  };
  if (!body.email.includes('@') || !body.first_name || !body.last_name) return null;
  if (body.password.length < PASSWORD_MIN_LENGTH) return null;
  return body;
}

export function fullName(user: Pick<ApiUser, 'first_name' | 'last_name'>): string {
  return `${user.first_name} ${user.last_name}`.trim();
}

/** Active people first, then by name, so the list reads like a staff list. */
export function orderUsers(users: readonly ApiUser[]): ApiUser[] {
  return [...users].sort(
    (a, b) =>
      Number(a.status !== 'active') - Number(b.status !== 'active') ||
      fullName(a).localeCompare(fullName(b)),
  );
}

/* -------------------------------------------------------------------- roles */

export type ApiRole = {
  id: string;
  name: string;
  key: string;
  description: string | null;
  status: 'active' | 'inactive';
  permission_codes: string[];
};

export type ApiPermission = { code: string; description: string };

export type PermissionGroup = { area: string; codes: string[] };

/** The catalogue, grouped by what it is about, groups and codes in a stable order. */
export function groupPermissions(permissions: readonly ApiPermission[]): PermissionGroup[] {
  const groups = new Map<string, string[]>();
  for (const { code } of permissions) {
    const area = code.split('.')[0] ?? code;
    groups.set(area, [...(groups.get(area) ?? []), code]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([area, codes]) => ({ area, codes: [...codes].sort() }));
}

/**
 * A permission in the reader's language: the area and the verb, each
 * translated once. A code with no translation shows as itself rather than
 * vanishing, so a new server permission is visible before it is named.
 */
export function permissionLabel(code: string, t: TFunction): string {
  const [area, verb] = code.split('.');
  if (!area || !verb) return code;
  const areaKey = `admin.area_${area}`;
  const verbKey = `admin.verb_${verb}`;
  const areaLabel = t(areaKey, { defaultValue: '' });
  const verbLabel = t(verbKey, { defaultValue: '' });
  return areaLabel && verbLabel ? `${areaLabel} · ${verbLabel}` : code;
}

/**
 * A key the server accepts, for a role named in any script. The name is what
 * people read; the key only has to be unique and stable.
 */
export function roleKeyFor(name: string, now: number = Date.now()): string {
  const ascii = name
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .slice(0, 60)
    .replace(/^_+|_+$/g, '');
  const suffix = now.toString(36);
  return ascii ? `${ascii}_${suffix}` : `role_${suffix}`;
}

export function samePermissions(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false;
  const set = new Set(a);
  return b.every((code) => set.has(code));
}

/* ------------------------------------------------------------------- errors */

const ADMIN_ERRORS: Record<string, string> = {
  last_administrator_protected: 'admin.error_last_admin',
  conflict: 'admin.error_conflict',
  not_found: 'admin.error_not_found',
};

export function adminErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    const key = ADMIN_ERRORS[error.code];
    if (key) return t(key);
  }
  return signInErrorMessage(error, t);
}
