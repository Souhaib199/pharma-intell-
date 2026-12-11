/**
 * Pharmacies (the depot's customers) and suppliers: the two lists of other
 * businesses the depot deals with. Both are a handful of plain text fields
 * keyed by a code the server keeps fixed, so one description of the fields
 * drives the form, the create body and the change set for each.
 */

export type PartyStatus = 'active' | 'inactive' | 'suspended';

export type ApiPharmacy = {
  id: string;
  customer_code: string;
  legal_name: string;
  trade_name: string | null;
  status: PartyStatus;
  country_code: string;
  region_code: string | null;
  region_name: string | null;
  locality: string | null;
  postal_address: string | null;
  business_phone: string | null;
  business_email: string | null;
  legal_form?: string | null;
  register_number?: string | null;
  tax_id?: string | null;
  statistical_id?: string | null;
  taxation_article?: string | null;
  pharmacist_licence_number?: string | null;
};

export type ApiSupplier = {
  id: string;
  supplier_code: string;
  legal_name: string;
  display_name: string | null;
  country_code: string;
  business_phone: string | null;
  business_email: string | null;
  address: string | null;
  status: 'active' | 'inactive';
  product_count?: number;
};

export type ApiTerms = {
  payment_term_days: number;
  grace_period_days: number;
  payment_terms_enabled: boolean;
  /** "customer" when this customer has its own terms, "tenant" for the company's. */
  source: string;
  credit_limit?: string | null;
};

export type ApiInvitation = {
  id: string;
  email: string;
  role: PortalRole;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  invitation_url?: string | null;
};

export type ApiMember = {
  portal_user_id: string;
  email: string;
  role: PortalRole;
  status: 'active' | 'disabled' | string;
  activated_at: string | null;
  disabled_at: string | null;
};

export type ApiPortalAccess = { invitations: ApiInvitation[]; members: ApiMember[] };

export const PORTAL_ROLES = ['buyer', 'pharmacy_admin', 'cashier', 'viewer'] as const;
export type PortalRole = (typeof PORTAL_ROLES)[number];

export type FieldSpec = {
  key: string;
  /** i18n key of the label. */
  label: string;
  max: number;
  required?: boolean;
  /** Fixed once the record exists. */
  createOnly?: boolean;
  /** Codes, numbers, phones and emails read left to right in every language. */
  ltr?: boolean;
  type?: 'email' | 'tel';
  /** Typed as upper case: codes and country codes. */
  upper?: boolean;
  wide?: boolean;
};

export const PHARMACY_FIELDS: readonly FieldSpec[] = [
  {
    key: 'customer_code',
    label: 'parties.customer_code',
    max: 32,
    required: true,
    createOnly: true,
    ltr: true,
    upper: true,
  },
  { key: 'legal_name', label: 'parties.legal_name', max: 255, required: true },
  { key: 'trade_name', label: 'parties.trade_name', max: 255 },
  { key: 'business_phone', label: 'parties.phone', max: 32, ltr: true, type: 'tel' },
  { key: 'business_email', label: 'parties.email', max: 320, ltr: true, type: 'email' },
  { key: 'region_code', label: 'parties.region_code', max: 32, ltr: true },
  { key: 'region_name', label: 'parties.region_name', max: 120 },
  { key: 'locality', label: 'parties.locality', max: 120 },
  { key: 'postal_address', label: 'parties.address', max: 500, wide: true },
];

/** What prints about the buyer on an invoice. An invoice is not issued without the NIF and RC. */
export const PHARMACY_LEGAL_FIELDS: readonly FieldSpec[] = [
  { key: 'tax_id', label: 'parties.nif', max: 32, ltr: true },
  { key: 'register_number', label: 'parties.rc', max: 40, ltr: true },
  { key: 'statistical_id', label: 'parties.nis', max: 32, ltr: true },
  { key: 'taxation_article', label: 'parties.article', max: 40, ltr: true },
  { key: 'legal_form', label: 'parties.legal_form', max: 80 },
  { key: 'pharmacist_licence_number', label: 'parties.licence', max: 40, ltr: true },
];

export const SUPPLIER_FIELDS: readonly FieldSpec[] = [
  {
    key: 'supplier_code',
    label: 'parties.supplier_code',
    max: 32,
    required: true,
    createOnly: true,
    ltr: true,
    upper: true,
  },
  { key: 'legal_name', label: 'parties.legal_name', max: 255, required: true },
  { key: 'display_name', label: 'parties.display_name', max: 255 },
  { key: 'country_code', label: 'parties.country', max: 2, ltr: true, upper: true },
  { key: 'business_phone', label: 'parties.phone', max: 32, ltr: true, type: 'tel' },
  { key: 'business_email', label: 'parties.email', max: 320, ltr: true, type: 'email' },
  { key: 'address', label: 'parties.address', max: 500, wide: true },
];

export type Draft = Record<string, string>;

const CODE = /^[A-Z0-9][A-Z0-9-]{2,31}$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function draftOf(
  record: Record<string, unknown> | null,
  fields: readonly FieldSpec[],
): Draft {
  const draft: Draft = {};
  for (const field of fields) {
    const value = record?.[field.key];
    draft[field.key] = typeof value === 'string' ? value : '';
  }
  if (record && typeof record.status === 'string') draft.status = record.status;
  return draft;
}

/** The i18n key of the first thing wrong with the draft, or null. */
export function draftProblem(
  draft: Draft,
  fields: readonly FieldSpec[],
  creating: boolean,
): string | null {
  for (const field of fields) {
    if (field.createOnly && !creating) continue;
    const value = (draft[field.key] ?? '').trim();
    if (field.required && !value) return 'parties.problem_required';
    if (value.length > field.max) return 'parties.problem_too_long';
    if (field.upper && field.max === 32 && value && !CODE.test(value.toUpperCase())) {
      return 'parties.problem_code';
    }
    if (field.key === 'country_code' && value && !/^[A-Za-z]{2}$/.test(value)) {
      return 'parties.problem_country';
    }
    if (field.type === 'email' && value && !EMAIL.test(value)) return 'parties.problem_email';
  }
  return null;
}

function clean(field: FieldSpec, raw: string | undefined): string | null {
  const value = (raw ?? '').trim();
  if (!value) return null;
  return field.upper ? value.toUpperCase() : value;
}

/** Only the fields with something in them: the server fills the rest. */
export function createBody(
  draft: Draft,
  fields: readonly FieldSpec[],
): Record<string, string> | null {
  if (draftProblem(draft, fields, true)) return null;
  const body: Record<string, string> = {};
  for (const field of fields) {
    const value = clean(field, draft[field.key]);
    if (value !== null) body[field.key] = value;
  }
  return body;
}

/** What changed, with an emptied field sent as null so the server clears it. Null when nothing did. */
export function patchBody(
  record: Record<string, unknown>,
  draft: Draft,
  fields: readonly FieldSpec[],
): Record<string, string | null> | null {
  if (draftProblem(draft, fields, false)) return null;
  const patch: Record<string, string | null> = {};
  for (const field of fields) {
    if (field.createOnly) continue;
    const before = typeof record[field.key] === 'string' ? (record[field.key] as string) : null;
    const after = clean(field, draft[field.key]);
    if ((before ?? null) !== after) {
      // A required field is never cleared; the problem check above stops that.
      patch[field.key] = after;
    }
  }
  if (draft.status && draft.status !== record.status) patch.status = draft.status;
  return Object.keys(patch).length ? patch : null;
}

/** "NIF and RC" style list of what an invoice to this pharmacy still lacks. */
export function missingForInvoice(pharmacy: ApiPharmacy): ('nif' | 'rc')[] {
  const missing: ('nif' | 'rc')[] = [];
  if (!pharmacy.tax_id) missing.push('nif');
  if (!pharmacy.register_number) missing.push('rc');
  return missing;
}

export type TermsDraft = { days: string; grace: string; limit: string };

export function termsDraft(terms: ApiTerms): TermsDraft {
  return {
    days: terms.source === 'customer' ? String(terms.payment_term_days) : '',
    grace: terms.source === 'customer' ? String(terms.grace_period_days) : '',
    limit: terms.credit_limit ?? '',
  };
}

const WHOLE_DAYS = /^\d{1,3}$/;
const AMOUNT = /^\d{1,16}(\.\d{1,2})?$/;

export function termsProblem(draft: TermsDraft): string | null {
  for (const days of [draft.days, draft.grace]) {
    const value = days.trim();
    if (value && (!WHOLE_DAYS.test(value) || Number(value) > 365)) return 'parties.problem_days';
  }
  const limit = draft.limit.trim().replace(',', '.');
  if (limit && !AMOUNT.test(limit)) return 'parties.problem_amount';
  return null;
}

/**
 * The change to send. Days left empty keep whatever applies now (the server
 * cannot clear a customer's own days back to the company's), and an emptied
 * limit is sent as null: no limit.
 */
export function termsPatch(
  terms: ApiTerms,
  draft: TermsDraft,
): Record<string, number | string | null> | null {
  if (termsProblem(draft)) return null;
  const patch: Record<string, number | string | null> = {};
  const days = draft.days.trim();
  const grace = draft.grace.trim();
  if (days && (terms.source !== 'customer' || Number(days) !== terms.payment_term_days)) {
    patch.payment_term_days = Number(days);
  }
  if (grace && (terms.source !== 'customer' || Number(grace) !== terms.grace_period_days)) {
    patch.grace_period_days = Number(grace);
  }
  const limit = draft.limit.trim().replace(',', '.');
  const before = terms.credit_limit ?? null;
  const after = limit ? limit : null;
  if (after === null ? before !== null : before === null || Number(after) !== Number(before)) {
    patch.credit_limit = after;
  }
  return Object.keys(patch).length ? patch : null;
}

/**
 * The invitation link on this site. The server builds it from its own idea
 * of where the website lives, which on a fresh deployment can still be the
 * developer's machine; the page the staff member is on is always right.
 */
export function inviteLink(url: string, origin: string): string {
  try {
    const parsed = new URL(url);
    return `${origin}${parsed.pathname}${parsed.search}`;
  } catch {
    return url;
  }
}

export function searchTerm(raw: string): string {
  return raw.trim().slice(0, 100);
}
