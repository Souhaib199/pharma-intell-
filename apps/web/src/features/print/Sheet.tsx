/** The frame every printed document shares: who is selling, who is buying,
 * and the identifiers that make the paper a legal document.
 *
 * Kept in one place because the header is the part that must not drift.
 * Two descriptions of the seller would eventually disagree, and the one on
 * the invoice is the one that carries a fine.
 */

import type { ReactNode } from 'react';

import type { Party } from './documents';

/** A value that must appear, printed as a ruled blank when it is missing. */
function Value({ children }: { children: string | null | undefined }) {
  if (!children) return <span className="doc-blank" aria-label="à renseigner" />;
  return <span className="doc-code">{children}</span>;
}

function Row({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <>
      <span className="doc-label">{label}</span>
      <Value>{value}</Value>
    </>
  );
}

export function SellerBlock({ seller }: { seller: Party }) {
  return (
    <div>
      <h1 className="doc-seller-name" dir="auto">
        {seller.name}
        {/* "AT PHARM SARL" needs no "— SARL" after it. */}
        {seller.legal_form && !seller.name.includes(seller.legal_form)
          ? ` — ${seller.legal_form}`
          : ''}
      </h1>
      {seller.activity_nature ? (
        <p className="doc-seller-activity" dir="auto">
          {seller.activity_nature}
        </p>
      ) : null}
      <div className="doc-identity">
        <Row label="Adresse" value={seller.address} />
        <Row label="Tél." value={seller.phone} />
        {seller.email ? <Row label="E-mail" value={seller.email} /> : null}
        <Row label="RC" value={seller.register_number} />
        <Row label="NIF" value={seller.tax_id} />
        <Row label="NIS" value={seller.statistical_id} />
        <Row label="Art. imp." value={seller.taxation_article} />
      </div>
    </div>
  );
}

export function DocumentBox({
  title,
  arabic,
  rows,
}: {
  title: string;
  arabic: string;
  rows: Array<[string, string | null | undefined]>;
}) {
  return (
    <div className="doc-type">
      <h2 className="doc-type-title">
        {title}
        <span className="doc-type-arabic" lang="ar" dir="rtl">
          {arabic}
        </span>
      </h2>
      <div className="doc-type-rows">
        {rows.map(([label, value]) => (
          <Row key={label} label={label} value={value} />
        ))}
      </div>
    </div>
  );
}

export function BuyerBlock({ buyer, heading }: { buyer: Party; heading: string }) {
  return (
    <section className="doc-party">
      <div className="doc-party-head">
        {heading} /{' '}
        <bdi lang="ar" dir="rtl">
          العميل
        </bdi>
      </div>
      <div className="doc-party-body">
        <p className="doc-party-name" dir="auto">
          {buyer.name}
        </p>
        <div className="doc-identity">
          <Row label="Code client" value={buyer.customer_code} />
          <Row label="Adresse" value={buyer.address} />
          {buyer.phone ? <Row label="Tél." value={buyer.phone} /> : null}
          {buyer.pharmacist_licence_number ? (
            <Row label="Agrément" value={buyer.pharmacist_licence_number} />
          ) : null}
        </div>
        <div className="doc-identity">
          <Row label="RC" value={buyer.register_number} />
          <Row label="NIF" value={buyer.tax_id} />
          <Row label="NIS" value={buyer.statistical_id} />
          {buyer.taxation_article ? <Row label="Art. imp." value={buyer.taxation_article} /> : null}
        </div>
      </div>
    </section>
  );
}

/** A caption row inside the table head.
 *
 * `thead` repeats on every printed page, so this is what stops page two
 * of a four-page invoice being an anonymous list of medicines once it has
 * been separated from page one in a filing cabinet.
 */
export function TableRef({ columns, children }: { columns: number; children: string }) {
  return (
    <tr className="doc-table-ref">
      <th colSpan={columns}>{children}</th>
    </tr>
  );
}

export function Signatures({ columns }: { columns: string[] }) {
  return (
    <div className="doc-signatures">
      {columns.map((column) => (
        <div key={column} className="doc-signature">
          {column}
        </div>
      ))}
    </div>
  );
}

/** A draft or cancelled document, marked across its face. */
export function Stamp({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <div className="doc-stamp" aria-hidden="true">
      <span>{text}</span>
    </div>
  );
}

export function Sheet({ stamp, children }: { stamp?: string | null; children: ReactNode }) {
  return (
    <div className="sheet" lang="fr" dir="ltr">
      <div className="doc-frame">
        <Stamp text={stamp ?? null} />
        {children}
      </div>
    </div>
  );
}
