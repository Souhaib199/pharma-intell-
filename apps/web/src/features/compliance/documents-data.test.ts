import { describe, expect, it } from 'vitest';

import {
  type ApiRegulatoryDocument,
  EMPTY_DRAFT,
  draftBody,
  draftFrom,
  orderDocuments,
  toDocument,
} from './documents-data';

function raw(overrides: Partial<ApiRegulatoryDocument>): ApiRegulatoryDocument {
  return {
    id: 'doc',
    warehouse_id: null,
    warehouse_code: null,
    document_type: 'licence',
    title: 'Agrément',
    reference: null,
    issued_on: null,
    expires_on: '2027-06-30',
    notice_days: 90,
    notes: null,
    status: 'current',
    days_left: 200,
    standing: 'ok',
    has_file: false,
    original_filename: null,
    ...overrides,
  };
}

describe('the list of papers', () => {
  it('puts expired papers first, then those to renew, replaced ones last', () => {
    const items = [
      raw({ id: 'ok', standing: 'ok', expires_on: '2027-01-01' }),
      raw({ id: 'old', status: 'superseded', standing: null, expires_on: '2025-01-01' }),
      raw({ id: 'due', standing: 'due', expires_on: '2027-02-01' }),
      raw({ id: 'expired', standing: 'expired', expires_on: '2026-11-01' }),
    ].map(toDocument);
    expect(orderDocuments(items).map((item) => item.id)).toEqual(['expired', 'due', 'ok', 'old']);
  });

  it('knows whether a scan is attached', () => {
    const item = toDocument(raw({ has_file: true, original_filename: 'agrement.pdf' }));
    expect(item.hasFile).toBe(true);
    expect(item.filename).toBe('agrement.pdf');
  });
});

describe('the form', () => {
  const filled = {
    ...EMPTY_DRAFT,
    type: 'licence' as const,
    title: '  Agrément du dépôt ',
    expiresOn: '2027-06-30',
    noticeDays: '60',
  };

  it('does not send until the warning period is chosen', () => {
    expect(draftBody({ ...filled, noticeDays: '' })).toBeNull();
    expect(draftBody({ ...filled, noticeDays: '0' })).toBeNull();
    expect(draftBody({ ...filled, noticeDays: 'soon' })).toBeNull();
  });

  it('refuses an issue date after the expiry date', () => {
    expect(draftBody({ ...filled, issuedOn: '2027-07-01' })).toBeNull();
  });

  it('sends what was typed, trimmed, with blanks as empty', () => {
    expect(draftBody(filled)).toEqual({
      document_type: 'licence',
      title: 'Agrément du dépôt',
      reference: null,
      issued_on: null,
      expires_on: '2027-06-30',
      notice_days: 60,
      warehouse_id: null,
      notes: null,
    });
  });

  it('fills the form from a paper for editing or renewal', () => {
    const draft = draftFrom(toDocument(raw({ reference: 'AG-0', notice_days: 45 })));
    expect(draft.reference).toBe('AG-0');
    expect(draft.noticeDays).toBe('45');
    expect(draft.warehouseId).toBe('');
  });
});
