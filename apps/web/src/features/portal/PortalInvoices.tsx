import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { ChevronDown, Loader2 } from 'lucide-react';

import { cn } from '../../lib/cn';
import { isoDate, money, qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Badge } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import {
  type ApiPortalFinance,
  type ApiPortalInvoice,
  type ApiPortalInvoicePage,
  type InvoiceState,
  invoiceState,
  localDay,
  sortForPharmacy,
} from './invoices-data';

const TONE: Record<InvoiceState, 'neutral' | 'brand' | 'success' | 'warn' | 'danger'> = {
  to_pay: 'brand',
  part_paid: 'warn',
  paid: 'success',
  overdue: 'danger',
  cancelled: 'neutral',
};

/**
 * What the pharmacy owes, in one line it can act on. The detail of each
 * invoice is below; this is the number a pharmacist checks before paying
 * the driver or writing a cheque.
 */
function Owed() {
  const { t } = useTranslation();
  const query = useQuery({
    queryKey: ['portal', 'finance'],
    queryFn: () => api.get('/api/v1/portal/account/finance'),
  });
  const finance = query.data as ApiPortalFinance | undefined;

  if (query.isPending || query.error || !finance) return null;
  const nothing = Number(finance.outstanding) <= 0;

  return (
    <section className="mt-4 rounded-2xl bg-linear-to-r from-brand-600 to-accent-500 p-4 text-white">
      <p className="text-xs text-white/85">{t('portal.inv_owed')}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums">
        <bdi>{money(finance.outstanding, finance.currency_code)}</bdi>
      </p>
      {nothing ? (
        <p className="mt-1 text-xs text-white/85">{t('portal.inv_all_paid')}</p>
      ) : (
        <p className="mt-1 text-xs text-white/85">
          {t('portal.inv_unpaid_count', { invoices: finance.unpaid_invoice_count })}
        </p>
      )}
      {Number(finance.overdue) > 0 ? (
        <p className="mt-3 rounded-lg bg-white/15 px-3 py-1.5 text-xs font-medium">
          <bdi>
            {t('portal.inv_overdue_count', {
              invoices: finance.overdue_invoice_count,
              amount: money(finance.overdue, finance.currency_code),
            })}
          </bdi>
        </p>
      ) : null}
    </section>
  );
}

function Figure({
  label,
  value,
  strong,
  late,
}: {
  label: string;
  value: string;
  strong?: boolean;
  late?: boolean;
}) {
  return (
    <div className="min-w-0">
      <p className="text-[0.6875rem] text-ink-400">{label}</p>
      <p
        className={cn(
          'mt-0.5 truncate text-sm tabular-nums',
          strong ? 'font-semibold text-ink-900' : 'text-ink-700',
          late && 'font-semibold text-sev-critical',
        )}
      >
        <bdi>{value}</bdi>
      </p>
    </div>
  );
}

function InvoiceCard({ invoice, today }: { invoice: ApiPortalInvoice; today: string }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const state = invoiceState(invoice, today);
  const currency = invoice.currency_code;
  const detailsId = `invoice-${invoice.id}`;

  return (
    <article className="rounded-(--radius-card) bg-white p-4 shadow-(--shadow-card)">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="code text-[0.8125rem] font-medium text-ink-900">
            <bdi>{invoice.invoice_number}</bdi>
          </p>
          <p className="mt-0.5 text-xs text-ink-500">
            <bdi>{t('portal.inv_order', { number: invoice.order_number })}</bdi>
          </p>
        </div>
        <Badge tone={TONE[state]} className="shrink-0">
          {t(`portal.inv_state_${state}`)}
        </Badge>
      </header>

      <div className="mt-3 grid grid-cols-2 gap-3">
        <Figure label={t('portal.inv_issued')} value={isoDate(invoice.issue_date)} />
        <Figure
          label={t('portal.inv_due')}
          value={isoDate(invoice.due_date)}
          late={state === 'overdue'}
        />
      </div>

      <div className="mt-3 grid grid-cols-3 gap-3 border-t border-ink-100 pt-3">
        <Figure label={t('portal.inv_total')} value={money(invoice.grand_total, currency)} />
        <Figure label={t('portal.inv_paid')} value={money(invoice.amount_paid, currency)} />
        <Figure label={t('portal.inv_left')} value={money(invoice.outstanding, currency)} strong />
      </div>

      <button
        type="button"
        aria-expanded={open}
        aria-controls={detailsId}
        onClick={() => setOpen((value) => !value)}
        className="mt-3 flex h-11 w-full items-center justify-center gap-1.5 rounded-lg bg-ink-50 text-xs font-medium text-brand-700"
      >
        {open ? t('portal.inv_details_hide') : t('portal.inv_details_show')}
        <ChevronDown
          className={cn('size-4 transition-transform', open && 'rotate-180')}
          aria-hidden
        />
      </button>

      {open ? (
        <div id={detailsId} className="mt-3 space-y-4">
          <div>
            <h3 className="text-xs font-semibold text-ink-700">{t('portal.inv_lines')}</h3>
            <ul className="mt-2 space-y-2">
              {invoice.lines.map((line) => (
                <li key={line.product_code} className="flex items-baseline gap-3">
                  <div className="min-w-0 flex-1">
                    <p dir="auto" className="truncate text-sm text-ink-700">
                      {line.product_name}
                    </p>
                    <p className="text-[0.6875rem] text-ink-400">
                      <bdi>
                        {t('portal.inv_qty_price', {
                          quantity: qty(line.quantity),
                          price: money(line.unit_price, currency),
                        })}
                      </bdi>
                    </p>
                  </div>
                  <span className="shrink-0 text-sm text-ink-900 tabular-nums">
                    <bdi>{money(line.line_total, currency)}</bdi>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold text-ink-700">{t('portal.inv_payments')}</h3>
            {invoice.payments.length === 0 ? (
              <p className="mt-2 text-xs text-ink-500">{t('portal.inv_no_payments')}</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {invoice.payments.map((payment) => (
                  <li
                    key={`${payment.payment_number}-${payment.created_at}`}
                    className="flex items-baseline justify-between gap-3 text-xs"
                  >
                    <span className="text-ink-600">
                      <bdi className="code">{payment.payment_number}</bdi>{' '}
                      <bdi className="text-ink-400">{isoDate(payment.created_at)}</bdi>
                    </span>
                    <span className="shrink-0 font-medium text-accent-700 tabular-nums">
                      <bdi>{money(payment.amount, currency)}</bdi>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}
    </article>
  );
}

export function PortalInvoices() {
  const { t } = useTranslation();
  const query = useQuery({
    queryKey: ['portal', 'invoices'],
    queryFn: () => api.get('/api/v1/portal/invoices', { page: 1, page_size: 50 }),
  });
  const today = localDay();
  const invoices = sortForPharmacy(
    (query.data as ApiPortalInvoicePage | undefined)?.items ?? [],
    today,
  );

  return (
    <div className="px-4 pt-5 pb-28">
      <h1 className="text-lg font-semibold text-ink-900">{t('portal.inv_title')}</h1>

      <Owed />

      {query.isPending ? (
        <p className="mt-6 flex items-center justify-center gap-2 text-sm text-ink-500">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t('common.loading')}
        </p>
      ) : query.error ? (
        <div className="mt-6 rounded-2xl bg-white px-5 py-10 text-center shadow-(--shadow-card)">
          <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
          <p dir="auto" className="mt-1 text-xs text-ink-500">
            {signInErrorMessage(query.error, t)}
          </p>
        </div>
      ) : invoices.length === 0 ? (
        <p className="mt-6 rounded-2xl bg-white px-5 py-12 text-center text-sm text-ink-500 shadow-(--shadow-card)">
          {t('portal.inv_none')}
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          {invoices.map((invoice) => (
            <InvoiceCard key={invoice.id} invoice={invoice} today={today} />
          ))}
        </div>
      )}
    </div>
  );
}
