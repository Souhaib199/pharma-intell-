/** Facture.
 *
 * The tax document. Décret exécutif 05-468 decides most of what is on this
 * page: both parties identified by RC, NIF and NIS, a precise designation
 * and quantity per line, the unit price excluding tax, the tax shown
 * separately, and the total in figures and in letters.
 *
 * The tax line prints the sentence the depot's accountant wrote, verbatim.
 * MedixOS does not decide whether a medicine is exempt under article 9 or
 * reduced under article 23, and a wrong invoice is fined where a wrong
 * opinion is not.
 */

import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router-dom';

import { api } from '../../lib/api/client';
import { amount, frDate, type InvoiceDocument, stampFor, units } from './documents';
import { PrintBar, PrintState } from './PrintBar';
import { BuyerBlock, DocumentBox, SellerBlock, Sheet, Signatures, TableRef } from './Sheet';
import './print.css';

export function InvoicePage() {
  const { t } = useTranslation();
  const { invoiceId } = useParams<{ invoiceId: string }>();
  const query = useQuery({
    queryKey: ['invoice-document', invoiceId],
    queryFn: () => api.getAt<InvoiceDocument>(`/api/v1/invoices/${invoiceId}/document`),
    enabled: Boolean(invoiceId),
  });

  if (query.isPending) return <PrintState>{t('print.loading')}</PrintState>;
  if (query.isError || !query.data) return <PrintState>{t('print.failed')}</PrintState>;

  const invoice = query.data;
  const currency = invoice.currency_code === 'DZD' ? 'DA' : invoice.currency_code;

  return (
    <>
      <PrintBar
        title={`${t('print.invoice')} ${invoice.invoice_number}`}
        missing={invoice.missing_mentions}
      />
      <div className="print-board">
        <Sheet stamp={stampFor(invoice.status)}>
          <header className="doc-head">
            <SellerBlock seller={invoice.seller} />
            <DocumentBox
              title="FACTURE"
              arabic="فاتورة"
              rows={[
                ['N°', invoice.invoice_number],
                ['Date', frDate(invoice.issue_date)],
                ['Commande', invoice.order_number],
                ['Livraison', invoice.delivery_numbers.join(', ') || null],
                ['Échéance', frDate(invoice.due_date)],
              ]}
            />
          </header>

          <BuyerBlock buyer={invoice.buyer} heading="Client" />

          <table className="doc-table">
            <thead>
              <TableRef columns={5}>
                {`Facture N° ${invoice.invoice_number} — ${invoice.buyer.name}`}
              </TableRef>
              <tr>
                <th style={{ width: '28mm' }}>Réf.</th>
                <th>Désignation</th>
                <th style={{ width: '16mm' }} className="num">
                  Qté
                </th>
                <th style={{ width: '26mm' }} className="num">
                  P.U. HT
                </th>
                <th style={{ width: '30mm' }} className="num">
                  Montant HT
                </th>
              </tr>
            </thead>
            <tbody>
              {invoice.lines.map((line, index) => (
                <tr key={`${line.product_code}-${index}`}>
                  <td className="doc-code">{line.product_code}</td>
                  <td dir="auto">{line.designation}</td>
                  <td className="num">{units(line.quantity)}</td>
                  <td className="num">{amount(line.unit_price)}</td>
                  <td className="num">{amount(line.line_total)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="doc-after">
            <div>
              <p className="doc-label" style={{ margin: 0 }}>
                Conditions de règlement
              </p>
              <div className="doc-identity">
                <span className="doc-label">Échéance</span>
                <span className="doc-code">{frDate(invoice.due_date)}</span>
                {invoice.payment_term_days !== null ? (
                  <>
                    <span className="doc-label">Délai</span>
                    <span className="doc-code">{invoice.payment_term_days} jours</span>
                  </>
                ) : null}
                {invoice.seller.bank_name ? (
                  <>
                    <span className="doc-label">Banque</span>
                    <span dir="auto">{invoice.seller.bank_name}</span>
                  </>
                ) : null}
                {invoice.seller.bank_account_number ? (
                  <>
                    <span className="doc-label">RIB</span>
                    <span className="doc-code">{invoice.seller.bank_account_number}</span>
                  </>
                ) : null}
              </div>
            </div>

            <table className="doc-totals">
              <tbody>
                <tr>
                  <th>Total HT</th>
                  <td>
                    {amount(invoice.subtotal)} {currency}
                  </td>
                </tr>
                <tr>
                  <th>TVA</th>
                  <td>
                    {/* The amount the schema can express today is zero; the
                        sentence beneath says under what regime. */}
                    {amount(0)} {currency}
                  </td>
                </tr>
                <tr className="grand">
                  <th>Total à payer</th>
                  <td>
                    {amount(invoice.grand_total)} {currency}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          {invoice.tax_mention ? (
            <p style={{ marginTop: '2mm' }} dir="auto">
              <span className="doc-label">Régime de TVA </span>
              {invoice.tax_mention}
            </p>
          ) : null}

          <section className="doc-words">
            <span className="doc-label">Arrêtée la présente facture à la somme de : </span>
            <span className="doc-words-value" dir="auto">
              {invoice.total_in_words}
            </span>
          </section>

          <Signatures columns={['Le client', 'Le vendeur — cachet et signature']} />
        </Sheet>
      </div>
    </>
  );
}
