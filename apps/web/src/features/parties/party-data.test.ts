import { describe, expect, it } from 'vitest';

import {
  type ApiPharmacy,
  type ApiTerms,
  PHARMACY_FIELDS,
  PHARMACY_LEGAL_FIELDS,
  createBody,
  draftOf,
  inviteLink,
  missingForInvoice,
  patchBody,
  termsDraft,
  termsPatch,
} from './party-data';

const FIELDS = [...PHARMACY_FIELDS, ...PHARMACY_LEGAL_FIELDS];
const PHARMACY = {
  id: 'p',
  customer_code: 'TEST-PH-01',
  legal_name: 'TEST Pharmacie',
  trade_name: null,
  status: 'active',
  tax_id: '000000000000000',
  register_number: null,
} as unknown as ApiPharmacy;

describe('a pharmacy form', () => {
  it('sends only what was typed when adding, with the code in capitals', () => {
    const draft = { ...draftOf(null, FIELDS), customer_code: ' test-ph-02 ', legal_name: 'TEST X' };
    expect(createBody(draft, FIELDS)).toEqual({
      customer_code: 'TEST-PH-02',
      legal_name: 'TEST X',
    });
  });

  it('sends an emptied field as null and leaves the code alone when editing', () => {
    const draft = { ...draftOf(PHARMACY, FIELDS), tax_id: '', trade_name: 'TEST Centre' };
    expect(patchBody(PHARMACY, draft, FIELDS)).toEqual({ tax_id: null, trade_name: 'TEST Centre' });
    expect(patchBody(PHARMACY, draftOf(PHARMACY, FIELDS), FIELDS)).toBeNull();
  });

  it('refuses to clear the legal name', () => {
    expect(
      patchBody(PHARMACY, { ...draftOf(PHARMACY, FIELDS), legal_name: ' ' }, FIELDS),
    ).toBeNull();
  });

  it('names what an invoice still lacks', () => {
    expect(missingForInvoice(PHARMACY)).toEqual(['rc']);
    expect(missingForInvoice({ ...PHARMACY, tax_id: null })).toEqual(['nif', 'rc']);
  });
});

describe('payment terms', () => {
  const company: ApiTerms = {
    payment_term_days: 45,
    grace_period_days: 10,
    payment_terms_enabled: true,
    source: 'tenant',
    credit_limit: null,
  };

  it("starts empty when the company's terms apply, so nothing is set by accident", () => {
    expect(termsDraft(company)).toEqual({ days: '', grace: '', limit: '' });
    expect(termsPatch(company, termsDraft(company))).toBeNull();
  });

  it('sets days of its own even when they equal the company default', () => {
    expect(termsPatch(company, { days: '45', grace: '', limit: '' })).toEqual({
      payment_term_days: 45,
    });
  });

  it('reads a comma as the decimal point and clears an emptied limit', () => {
    expect(termsPatch(company, { days: '', grace: '', limit: '250000,50' })).toEqual({
      credit_limit: '250000.50',
    });
    const own = { ...company, source: 'customer', credit_limit: '1000.00' };
    expect(termsPatch(own, { days: '45', grace: '10', limit: '' })).toEqual({ credit_limit: null });
    expect(termsPatch(own, { days: '400', grace: '', limit: '' })).toBeNull();
  });
});

describe('an invitation link', () => {
  it('points at the site the staff member is on', () => {
    expect(
      inviteLink('http://localhost:5174/portal/activate?token=abc', 'https://app.example.test'),
    ).toBe('https://app.example.test/portal/activate?token=abc');
  });
});
