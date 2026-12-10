/** Shaping the document payloads for paper.
 *
 * The documents are in French whatever language the screen is in. A bon de
 * livraison is a French-language commercial document in Algeria, with the
 * Arabic heading alongside; printing one in English would make it useless
 * at the counter. Only the chrome around the page — the button, the
 * warning — follows the interface language.
 */

import type { components } from '../../lib/api/schema';

export type Party = components['schemas']['PartyIdentity'];
export type InvoiceDocument = components['schemas']['InvoiceDocument'];
export type InvoiceLine = components['schemas']['InvoiceDocumentLine'];
export type DeliveryDocument = components['schemas']['DeliveryDocument'];
export type DeliveryLine = components['schemas']['DeliveryDocumentLine'];
export type LabelSheet = components['schemas']['BatchLabelSheet'];
export type Label = components['schemas']['BatchLabel'];

const AMOUNT = new Intl.NumberFormat('fr-FR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const UNITS = new Intl.NumberFormat('fr-FR');

/** Amounts in the Algerian convention: space thousands, comma decimal. */
export function amount(value: string | number): string {
  const parsed = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(parsed) ? AMOUNT.format(parsed) : '—';
}

export function units(value: number): string {
  return UNITS.format(value);
}

/** A date the API gave as YYYY-MM-DD, printed dd/MM/yyyy.
 *
 * Split rather than parsed. `new Date('2026-12-10')` is midnight UTC, and
 * formatting that locally moves the day in half the world's timezones — on
 * a document where the date is a legal fact.
 */
export function frDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const [year, month, day] = iso.slice(0, 10).split('-');
  return year && month && day ? `${day}/${month}/${year}` : null;
}

/** Medicine expiry is a month, not a day. */
export function frMonth(iso: string): string {
  const [year, month] = iso.slice(0, 7).split('-');
  return year && month ? `${month}/${year}` : iso;
}

const STAMP_TIME = new Intl.DateTimeFormat('fr-FR', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  // Algeria only, as the product is. The depot, the van and the pharmacy
  // are all in one timezone, and a received-at stamp read in another one
  // would be a different time than the one the pharmacist signed for.
  timeZone: 'Africa/Algiers',
});

export function frStamp(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? null : STAMP_TIME.format(at);
}

/** Storage conditions, in the words the warehouse screens already use. */
const STORAGE: Record<string, { badge: string | null; full: string }> = {
  ambient: { badge: null, full: 'Température ambiante' },
  refrigerated: { badge: '2-8 °C', full: 'Réfrigéré 2-8 °C' },
  frozen: { badge: 'CONGELÉ', full: 'Congelé' },
  controlled: { badge: 'SOUS CLÉ', full: 'Stupéfiants et psychotropes' },
};

export function storage(value: string): { badge: string | null; full: string } {
  return STORAGE[value] ?? { badge: value.toUpperCase(), full: value };
}

/** What a draft or cancelled document says across its face.
 *
 * A cancelled invoice is kept rather than deleted, marked so nobody files
 * it as live; a draft is not an invoice yet and must not read like one.
 */
export function stampFor(status: string): string | null {
  if (status === 'draft') return 'PROFORMA';
  if (status === 'void') return 'FACTURE ANNULÉE';
  return null;
}

export function deliveryStampFor(status: string): string | null {
  return status === 'cancelled' ? 'ANNULÉ' : null;
}

/** The decree's mentions, named in French for whoever is at the printer. */
const MENTIONS: Record<string, string> = {
  'seller.address': "l'adresse du vendeur",
  'seller.register_number': 'le numéro de registre de commerce (RC) du vendeur',
  'seller.tax_id': "le numéro d'identification fiscale (NIF) du vendeur",
  'seller.statistical_id': "le numéro d'identification statistique (NIS) du vendeur",
  'buyer.address': "l'adresse du client",
  'buyer.register_number': 'le registre de commerce (RC) du client',
  'buyer.tax_id': 'le NIF du client',
  'buyer.statistical_id': 'le NIS du client',
  'buyer.pharmacist_licence_number': "le numéro d'agrément de l'officine",
};

export function mentionNames(codes: string[]): string[] {
  return codes.map((code) => MENTIONS[code] ?? code);
}

/** Who signed for the boxes, in the document's language rather than the
 * database's. */
const CAPACITY: Record<string, string> = {
  pharmacist: "Pharmacien de l'officine",
  pharmacy_employee: "Employé(e) de l'officine",
  owner: 'Propriétaire',
  other: 'Autre',
};

export function capacity(value: string): string {
  return CAPACITY[value] ?? value;
}

/** Labels fill a sheet of eight; a part-filled last sheet is normal. */
export const LABELS_PER_SHEET = 8;

export function labelPages(labels: Label[]): Label[][] {
  const pages: Label[][] = [];
  for (let index = 0; index < labels.length; index += LABELS_PER_SHEET) {
    pages.push(labels.slice(index, index + LABELS_PER_SHEET));
  }
  return pages;
}

/** Repeat a lot's label once per carton rather than once per lot.
 *
 * A lot of 240 boxes put away as four cartons needs four labels, and the
 * warehouse knows the count; the sheet should not make someone print the
 * page four times.
 */
export function repeated(labels: Label[], copies: number): Label[] {
  const safe = Math.max(1, Math.min(copies, 20));
  return labels.flatMap((label) => Array.from({ length: safe }, () => label));
}
