import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Camera, Check, FileText, Loader2, ShieldAlert, TriangleAlert } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import { DEMO_INVOICE } from './demo-invoice';
import { type ReviewReport, toDraftPayload } from './adapters';
import {
  type Extracted,
  type ExtractedLine,
  type FlagCode,
  fieldStatus,
  lineTotal,
  needsAttention,
} from './intake-data';

// Each flag says what is wrong, not which field it sits in. Borrowing a
// nearby label leaves the accountant reading "Lot" and guessing whether
// that means it is missing, doubtful, or simply the column it came from.
const FLAG_LABEL: Record<FlagCode, string> = {
  no_lines: 'accounting.flag_no_lines',
  supplier_unclear: 'accounting.flag_supplier',
  invoice_number_unclear: 'accounting.flag_invoice_no',
  invoice_date_unclear: 'accounting.flag_invoice_date',
  expiry_unreadable: 'accounting.flag_expiry',
  quantity_unreadable: 'accounting.flag_quantity',
  batch_unreadable: 'accounting.flag_batch',
  product_unidentified: 'accounting.flag_product',
  total_mismatch: 'accounting.flag_total',
};

/**
 * A read value, with the machine's doubt made visible.
 *
 * An editable input rather than text: the point of the screen is that the
 * accountant corrects what is wrong here, not in a separate form.
 */
function ReadField<T extends string | number>({
  field,
  format,
  dir,
}: {
  field: Extracted<T>;
  format?: (value: T) => string;
  dir?: 'ltr' | 'auto';
}) {
  const status = fieldStatus(field);
  const shown = field.value === null ? '' : (format?.(field.value) ?? String(field.value));
  return (
    <span className="block">
      <input
        defaultValue={shown}
        dir={dir ?? 'auto'}
        className={cn(
          'h-8 w-full rounded-md bg-white px-2 text-xs text-ink-900 ring-1',
          status === 'ok'
            ? 'ring-ink-200'
            : 'bg-warn-100/60 font-medium ring-warn-500 focus:ring-2 focus:ring-warn-500',
        )}
      />
      {/* What was read, and how sure: a reviewer fixes "1l0" in a second
          once they can see it, and cannot fix it at all otherwise. */}
      {needsAttention(field) ? (
        <span className="mt-1 flex items-center gap-1.5 text-[0.625rem] text-warn-700">
          <span className="code">
            <bdi>{field.rawText ?? '—'}</bdi>
          </span>
          <span className="tabular-nums opacity-70">
            <bdi>{Math.round(field.confidence * 100)}%</bdi>
          </span>
        </span>
      ) : null}
    </span>
  );
}

function LineRow({ line, index }: { line: ExtractedLine; index: number }) {
  const flagged = [
    line.productLabel,
    line.productCode,
    line.batchNumber,
    line.expiryDate,
    line.quantity,
    line.unitPrice,
  ].some(needsAttention);
  return (
    <tr className={cn('align-top', flagged && 'bg-warn-100/25')}>
      <td className="px-3 py-2.5 text-[0.6875rem] text-ink-400 tabular-nums">
        <bdi>{index + 1}</bdi>
      </td>
      {/* The supplier's code sits under the name rather than in a column
          of its own: it is how a line is matched to the catalogue, but it
          is read far less often than the name, and a seventh column pushed
          the money off the screen. */}
      <td className="min-w-[15rem] px-3 py-2.5">
        <ReadField field={line.productLabel} />
        <span className="mt-1 block">
          <ReadField field={line.productCode} dir="ltr" />
        </span>
      </td>
      <td className="w-28 px-3 py-2.5">
        <ReadField field={line.batchNumber} dir="ltr" />
      </td>
      <td className="w-32 px-3 py-2.5">
        <ReadField field={line.expiryDate} dir="ltr" />
      </td>
      <td className="w-24 px-3 py-2.5">
        <ReadField field={line.quantity} dir="ltr" />
      </td>
      <td className="w-28 px-3 py-2.5">
        <ReadField field={line.unitPrice} dir="ltr" />
      </td>
      <td className="w-28 px-3 py-2.5 text-end text-xs font-medium text-ink-900 tabular-nums">
        <bdi>{money(lineTotal(line) ?? 0)}</bdi>
      </td>
    </tr>
  );
}

export function InvoiceIntakePage() {
  const { t } = useTranslation();
  // Until a photograph can be read, the draft is the one a person is
  // working on. What matters is that the checking below is the server's.
  const [invoice] = useState(DEMO_INVOICE);

  // The arithmetic and the confidence rules live on the server, where the
  // same checks will meet a scan. The browser sends the draft and renders
  // the verdict rather than keeping a second copy of the rules.
  const reviewQuery = useQuery({
    queryKey: ['supplier-invoice', 'review', invoice],
    queryFn: () =>
      api.post<ReviewReport>('/api/v1/supplier-invoices/review', toDraftPayload(invoice)),
  });

  const report = reviewQuery.data;
  const flags = useMemo(
    () =>
      (report?.flags ?? []).map((flag) => ({
        code: flag.code as FlagCode,
        lineIndex: flag.line_index,
      })),
    [report],
  );
  const blocking = useMemo(() => (report?.flags ?? []).filter((flag) => flag.blocking), [report]);
  const confirmable = report?.can_confirm_without_edits ?? false;
  const mismatch = report?.difference === undefined ? null : Number(report.difference);
  const serverTotal = report ? Number(report.computed_total) : null;

  if (reviewQuery.error) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
        <p dir="auto" className="mt-1 text-xs text-ink-500">
          {signInErrorMessage(reviewQuery.error, t)}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-100 px-5 py-3">
            <div className="flex items-center gap-2.5">
              <FileText className="size-4 shrink-0 text-ink-400" aria-hidden />
              <div>
                <p className="code text-[0.6875rem] text-ink-400">
                  <bdi>{invoice.provider}</bdi>
                </p>
                <h2 className="text-sm font-semibold text-ink-900">{t('accounting.lines')}</h2>
              </div>
            </div>
            <Button size="sm" variant="secondary">
              <Camera className="size-3.5" aria-hidden />
              {t('accounting.upload')}
            </Button>
          </header>

          <div className="grid grid-cols-2 gap-x-4 gap-y-3 border-b border-ink-100 px-5 py-4 sm:grid-cols-4">
            {(
              [
                ['accounting.supplier', invoice.supplierName, 'auto'],
                ['accounting.invoice_no', invoice.invoiceNumber, 'ltr'],
                ['accounting.invoice_date', invoice.invoiceDate, 'ltr'],
              ] as const
            ).map(([key, field, dir]) => (
              <label key={key} className="block">
                <span className="mb-1 block text-[0.6875rem] text-ink-500">{t(key)}</span>
                <ReadField field={field} dir={dir} />
              </label>
            ))}
            <div>
              <span className="mb-1 block text-[0.6875rem] text-ink-500">
                {t('accounting.stated_total')}
              </span>
              <span className="block h-8 text-sm leading-8 font-semibold text-ink-900 tabular-nums">
                <bdi>{money(invoice.statedTotal.value ?? 0)}</bdi>
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[46rem]">
              <thead>
                <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                  <th className="w-8 px-3 py-2" />
                  <th className="px-3 py-2 text-start font-medium">
                    {t('accounting.col_product')}
                  </th>
                  <th className="px-3 py-2 text-start font-medium">{t('accounting.col_batch')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('accounting.col_expiry')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('accounting.col_qty')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('accounting.col_price')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('accounting.col_total')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {invoice.lines.map((line, index) => (
                  <LineRow key={line.productCode.value ?? index} line={line} index={index} />
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t border-ink-200">
                  <td colSpan={6} className="px-3 py-2.5 text-end text-xs text-ink-500">
                    {t('accounting.computed_total')}
                  </td>
                  <td className="px-3 py-2.5 text-end text-sm font-semibold text-ink-900 tabular-nums">
                    <bdi>{serverTotal === null ? '—' : money(serverTotal)}</bdi>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </section>

        <aside className="space-y-4">
          <div
            className={cn(
              'rounded-(--radius-card) p-4 shadow-(--shadow-card)',
              flags.length === 0 ? 'bg-accent-50 ring-1 ring-accent-200' : 'bg-white',
            )}
          >
            <h2 className="flex items-center gap-2 text-xs font-semibold text-ink-900">
              {reviewQuery.isPending ? (
                <Loader2 className="size-4 shrink-0 animate-spin text-ink-400" aria-hidden />
              ) : flags.length === 0 ? (
                <Check className="size-4 shrink-0 text-accent-600" aria-hidden />
              ) : (
                <TriangleAlert className="size-4 shrink-0 text-warn-500" aria-hidden />
              )}
              {reviewQuery.isPending
                ? t('common.loading')
                : t(flags.length === 0 ? 'accounting.all_clear' : 'accounting.flags')}
            </h2>

            {mismatch !== null && Math.abs(mismatch) > 1 ? (
              // The one check the reader cannot mark itself down on: every
              // field can be read with total confidence and the invoice
              // still not add up.
              <p className="mt-3 rounded-lg bg-danger-100 px-3 py-2 text-xs text-sev-critical">
                <span className="font-semibold">{t('accounting.mismatch')} </span>
                <bdi className="tabular-nums">{money(mismatch)}</bdi>
              </p>
            ) : null}

            {flags.length > 0 ? (
              <ul className="mt-3 space-y-1.5">
                {flags.map((flag, position) => (
                  <li
                    key={`${flag.code}-${flag.lineIndex}-${position}`}
                    className="flex items-start gap-2 text-[0.6875rem] text-ink-600"
                  >
                    <span
                      className={cn(
                        'mt-1 size-1.5 shrink-0 rounded-full',
                        blocking.some(
                          (item) => item.code === flag.code && item.line_index === flag.lineIndex,
                        )
                          ? 'bg-sev-critical'
                          : 'bg-warn-500',
                      )}
                      aria-hidden
                    />
                    <span>
                      {t(FLAG_LABEL[flag.code])}
                      {flag.lineIndex !== null ? (
                        <span className="text-ink-400">
                          {' '}
                          <bdi>#{flag.lineIndex + 1}</bdi>
                        </span>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>

          <div className="rounded-(--radius-card) bg-white p-4 shadow-(--shadow-card)">
            {!confirmable ? (
              <p className="mb-3 flex items-start gap-2 text-[0.6875rem] text-ink-500">
                <ShieldAlert className="mt-0.5 size-3.5 shrink-0 text-ink-400" aria-hidden />
                {t('accounting.confirm_blocked')}
              </p>
            ) : null}
            <Button
              size="md"
              variant={confirmable ? 'success' : 'secondary'}
              disabled={!confirmable}
              className="w-full justify-center"
            >
              {t('accounting.confirm')}
            </Button>
            <p className="mt-2 text-center text-[0.625rem] text-ink-400">
              <bdi>
                {qty(invoice.lines.length)} · {t('accounting.lines')}
              </bdi>
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
