/** Étiquettes de lot.
 *
 * Read at knee height in an aisle, so the two things a picker needs — the
 * lot and the expiry — are the biggest things on it, and the storage
 * condition is inverted black because the cost of missing it is a broken
 * cold chain rather than a wasted walk.
 *
 * Printed on plain A4 to be guillotined along the dashed rules. Adhesive
 * stock in a named format needs the grid re-measured to that sheet, which
 * is a change to one stylesheet once the depot says which sheet it buys.
 */

import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';

import { api } from '../../lib/api/client';
import { Barcode } from './Barcode';
import {
  frMonth,
  type Label,
  type LabelSheet,
  labelPages,
  repeated,
  storage,
  units,
} from './documents';
import { PrintBar, PrintState } from './PrintBar';
import './print.css';

const COPIES = [1, 2, 4, 6];

export function LabelSheetPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const batchIds = params.getAll('batch');
  const copies = Number(params.get('copies') ?? '1') || 1;

  const query = useQuery({
    queryKey: ['batch-labels', batchIds, copies],
    queryFn: () => api.getAt<LabelSheet>('/api/v1/inventory/batch-labels', { batch_id: batchIds }),
    enabled: batchIds.length > 0,
  });

  if (batchIds.length === 0) return <PrintState>{t('print.no_batches')}</PrintState>;
  if (query.isPending) return <PrintState>{t('print.loading')}</PrintState>;
  if (query.isError || !query.data) return <PrintState>{t('print.failed')}</PrintState>;

  const pages = labelPages(repeated(query.data.labels, copies));

  return (
    <>
      <PrintBar title={t('print.labels')} missing={[]}>
        <label className="flex items-center gap-2 text-sm">
          {t('print.copies')}
          <select
            value={copies}
            onChange={(event) => {
              const next = new URLSearchParams(params);
              next.set('copies', event.target.value);
              setParams(next, { replace: true });
            }}
            className="rounded-md border border-white/30 bg-navy-800 px-2 py-1 text-white"
          >
            {COPIES.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </label>
      </PrintBar>
      <div className="print-board">
        {pages.map((page, index) => (
          <div key={index} className="sheet sheet--labels">
            <div className="label-grid">
              {page.map((label, position) => (
                <LabelCard key={`${label.batch_id}-${position}`} label={label} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

function LabelCard({ label }: { label: Label }) {
  const condition = storage(label.storage_class);
  return (
    <div className="label">
      <p className="label-name" dir="auto">
        {label.product_name}
        {label.strength ? ` ${label.strength}` : ''}
      </p>
      <p className="label-form" dir="auto">
        {[label.presentation, label.manufacturer].filter(Boolean).join(' — ')}
        {condition.badge ? <span className="doc-cold">{condition.badge}</span> : null}
      </p>

      <div className="label-figures">
        <div>
          <span className="doc-label">Lot</span>
          <span className="label-figure-value">{label.batch_number}</span>
        </div>
        <div>
          <span className="doc-label">Péremption</span>
          <span className="label-figure-value">{frMonth(label.expiry_date)}</span>
        </div>
      </div>

      <div className="label-barcode">
        <Barcode value={label.batch_number} />
      </div>
      <div className="label-foot">
        <div>
          <span className="doc-label">Réf.</span>
          <span className="doc-code">{label.product_code}</span>
        </div>
        <div>
          <span className="doc-label">Unités</span>
          <span className="doc-code">{units(label.quantity)}</span>
        </div>
        <div>
          <span className="doc-label">Emplacement</span>
          {label.location_code ? (
            <span className="doc-code">{label.location_code}</span>
          ) : (
            // A lot split across two shelves has no single location, and a
            // label naming one of them sends someone to the wrong shelf.
            <span className="doc-code">—</span>
          )}
        </div>
      </div>
    </div>
  );
}
