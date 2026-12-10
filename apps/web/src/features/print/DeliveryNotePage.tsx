/** Bon de livraison.
 *
 * The traceability document. Every line names its lot and its expiry,
 * because a recall starts from a lot number and has to be able to ask
 * which pharmacy holds it. The received column stays blank until somebody
 * counts: printing a zero on an uncounted delivery is the claim that the
 * pharmacy got nothing.
 */

import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router-dom';

import { api } from '../../lib/api/client';
import {
  type DeliveryDocument,
  capacity,
  deliveryStampFor,
  frDate,
  frMonth,
  frStamp,
  storage,
  units,
} from './documents';
import { PrintBar, PrintState } from './PrintBar';
import { BuyerBlock, DocumentBox, SellerBlock, Sheet, Signatures, TableRef } from './Sheet';
import './print.css';

export function DeliveryNotePage() {
  const { t } = useTranslation();
  const { deliveryId } = useParams<{ deliveryId: string }>();
  const query = useQuery({
    queryKey: ['delivery-document', deliveryId],
    queryFn: () => api.getAt<DeliveryDocument>(`/api/v1/deliveries/${deliveryId}/document`),
    enabled: Boolean(deliveryId),
  });

  if (query.isPending) return <PrintState>{t('print.loading')}</PrintState>;
  if (query.isError || !query.data) return <PrintState>{t('print.failed')}</PrintState>;

  const note = query.data;
  const counted = note.total_units_received !== null;

  return (
    <>
      <PrintBar
        title={`${t('print.delivery_note')} ${note.delivery_number}`}
        missing={note.missing_mentions}
      />
      <div className="print-board">
        <Sheet stamp={deliveryStampFor(note.status)}>
          <header className="doc-head">
            <SellerBlock seller={note.seller} />
            <DocumentBox
              title="BON DE LIVRAISON"
              arabic="وصل التسليم"
              rows={[
                ['N°', note.delivery_number],
                [
                  'Date',
                  frDate(note.delivered_at ?? note.dispatched_at) ?? frDate(note.planned_date),
                ],
                ['Commande', note.order_number],
                ['Facture', note.invoice_number],
                ['Véhicule', note.vehicle_registration],
              ]}
            />
          </header>

          <BuyerBlock buyer={note.buyer} heading="Livré à" />

          <table className="doc-table">
            <thead>
              <TableRef columns={counted ? 6 : 5}>
                {`Bon de livraison N° ${note.delivery_number} — ${note.buyer.name}`}
              </TableRef>
              <tr>
                <th style={{ width: '26mm' }}>Réf.</th>
                <th>Désignation</th>
                <th style={{ width: '26mm' }}>Lot</th>
                <th style={{ width: '20mm' }}>Péremption</th>
                <th style={{ width: '16mm' }} className="num">
                  Qté
                </th>
                {counted ? (
                  <th style={{ width: '16mm' }} className="num">
                    Reçu
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {note.lines.map((line, index) => {
                const condition = storage(line.storage_class);
                return (
                  <tr key={`${line.product_code}-${line.batch_number}-${index}`}>
                    <td className="doc-code">{line.product_code}</td>
                    <td dir="auto">
                      {line.designation}
                      {condition.badge ? <span className="doc-cold">{condition.badge}</span> : null}
                      {line.registration_reference ? (
                        <>
                          <br />
                          <span className="doc-label">
                            Enreg. <span className="doc-code">{line.registration_reference}</span>
                          </span>
                        </>
                      ) : null}
                    </td>
                    <td className="doc-code">{line.batch_number}</td>
                    <td className="doc-code">{frMonth(line.expiry_date)}</td>
                    <td className="num">{units(line.quantity_loaded)}</td>
                    {counted ? <td className="num">{units(line.quantity_received ?? 0)}</td> : null}
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <td colSpan={4}>Total unités</td>
                <td className="num">{units(note.total_units_loaded)}</td>
                {counted ? <td className="num">{units(note.total_units_received ?? 0)}</td> : null}
              </tr>
            </tfoot>
          </table>

          {note.proof ? (
            <section className="doc-party" style={{ marginTop: '4mm' }}>
              <div className="doc-party-head">Réception</div>
              <div className="doc-party-body">
                <div className="doc-identity">
                  <span className="doc-label">Reçu par</span>
                  <span dir="auto">{note.proof.received_by_name}</span>
                  <span className="doc-label">En qualité de</span>
                  <span>{capacity(note.proof.received_by_capacity)}</span>
                </div>
                <div className="doc-identity">
                  <span className="doc-label">Le</span>
                  <span className="doc-code">{frStamp(note.proof.received_at)}</span>
                  {note.proof.notes ? (
                    <>
                      <span className="doc-label">Réserves</span>
                      <span dir="auto">{note.proof.notes}</span>
                    </>
                  ) : null}
                </div>
              </div>
            </section>
          ) : null}

          {note.notes ? (
            <p style={{ marginTop: '3mm' }} dir="auto">
              <span className="doc-label">Observations </span>
              {note.notes}
            </p>
          ) : null}

          <Signatures
            columns={['Le préparateur', 'Le chauffeur', 'Le client — cachet et signature']}
          />
        </Sheet>
      </div>
    </>
  );
}
