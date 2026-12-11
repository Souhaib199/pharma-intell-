/**
 * Licences, cahiers des charges and other papers the house must keep valid.
 *
 * How far ahead to be warned is entered per paper. There is no default:
 * a licence that takes months to renew and a certificate renewed in a week
 * need different notice, and only the house knows which is which.
 */

export type DocumentType = 'licence' | 'cahier_des_charges' | 'other';
export type Standing = 'ok' | 'due' | 'expired';

export const DOCUMENT_TYPES: readonly DocumentType[] = ['licence', 'cahier_des_charges', 'other'];

export type RegulatoryDocument = {
  id: string;
  warehouseId: string | null;
  warehouseCode: string | null;
  type: DocumentType;
  title: string;
  reference: string | null;
  issuedOn: string | null;
  expiresOn: string;
  noticeDays: number;
  notes: string | null;
  status: 'current' | 'superseded' | 'withdrawn';
  daysLeft: number;
  standing: Standing | null;
  hasFile: boolean;
  filename: string | null;
};

export type ApiRegulatoryDocument = {
  id: string;
  warehouse_id: string | null;
  warehouse_code: string | null;
  document_type: DocumentType;
  title: string;
  reference: string | null;
  issued_on: string | null;
  expires_on: string;
  notice_days: number;
  notes: string | null;
  status: 'current' | 'superseded' | 'withdrawn';
  days_left: number;
  standing: Standing | null;
  has_file: boolean;
  original_filename: string | null;
};

export function toDocument(raw: ApiRegulatoryDocument): RegulatoryDocument {
  return {
    id: raw.id,
    warehouseId: raw.warehouse_id,
    warehouseCode: raw.warehouse_code,
    type: raw.document_type,
    title: raw.title,
    reference: raw.reference,
    issuedOn: raw.issued_on,
    expiresOn: raw.expires_on,
    noticeDays: raw.notice_days,
    notes: raw.notes,
    status: raw.status,
    daysLeft: raw.days_left,
    standing: raw.standing,
    hasFile: raw.has_file,
    filename: raw.original_filename,
  };
}

const STANDING_ORDER: Record<Standing, number> = { expired: 0, due: 1, ok: 2 };

/** Expired first, then due, then the rest by how soon they run out. Replaced papers last. */
export function orderDocuments(items: readonly RegulatoryDocument[]): RegulatoryDocument[] {
  const rank = (item: RegulatoryDocument) =>
    item.standing === null ? 3 : STANDING_ORDER[item.standing];
  return [...items].sort((a, b) => rank(a) - rank(b) || a.expiresOn.localeCompare(b.expiresOn));
}

export type DocumentDraft = {
  type: DocumentType | '';
  title: string;
  reference: string;
  issuedOn: string;
  expiresOn: string;
  noticeDays: string;
  warehouseId: string;
  notes: string;
};

export const EMPTY_DRAFT: DocumentDraft = {
  type: '',
  title: '',
  reference: '',
  issuedOn: '',
  expiresOn: '',
  noticeDays: '',
  warehouseId: '',
  notes: '',
};

export function draftFrom(item: RegulatoryDocument): DocumentDraft {
  return {
    type: item.type,
    title: item.title,
    reference: item.reference ?? '',
    issuedOn: item.issuedOn ?? '',
    expiresOn: item.expiresOn,
    noticeDays: String(item.noticeDays),
    warehouseId: item.warehouseId ?? '',
    notes: item.notes ?? '',
  };
}

/** The body the server takes, or null while a required field is missing or wrong. */
export function draftBody(draft: DocumentDraft): Record<string, unknown> | null {
  const notice = /^\d+$/.test(draft.noticeDays.trim())
    ? Number.parseInt(draft.noticeDays.trim(), 10)
    : null;
  if (draft.type === '' || !draft.title.trim() || !draft.expiresOn || !notice) return null;
  if (draft.issuedOn && draft.issuedOn > draft.expiresOn) return null;
  return {
    document_type: draft.type,
    title: draft.title.trim(),
    reference: draft.reference.trim() || null,
    issued_on: draft.issuedOn || null,
    expires_on: draft.expiresOn,
    notice_days: notice,
    warehouse_id: draft.warehouseId || null,
    notes: draft.notes.trim() || null,
  };
}
