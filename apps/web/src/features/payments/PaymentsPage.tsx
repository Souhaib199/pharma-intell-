import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, CircleCheck, TriangleAlert } from 'lucide-react';

import { cn } from '../../lib/cn';
import { isoDate, money } from '../../lib/format';
import { api } from '../../lib/api/client';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { signInErrorMessage } from '../auth/errors';
import {
  type ApiCustomerBalance,
  type ApiOpenInvoice,
  type ApiPayment,
  type ApiReceivablesSummary,
  type PaymentMethod,
  PAYMENT_METHODS,
  allocationProblem,
  centimes,
  fillOldestFirst,
  fromCentimes,
  leftOver,
  openInvoices,
  parseAmount,
  paymentBody,
} from './payments-data';

/**
 * Money coming in from pharmacies. The accountant picks a pharmacy, records
 * what it paid and how, and the payment is spread over its invoices, the one
 * due first taking it first, which they can change before saving. Whatever
 * is not applied stays on the pharmacy's account as credit.
 */

function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function Summary() {
  const { t } = useTranslation();
  const summary = useQuery({
    queryKey: ['receivables-summary'],
    queryFn: () => api.getAt<ApiReceivablesSummary>('/api/v1/receivables/summary'),
  });
  if (!summary.data) return null;
  const data = summary.data;
  return (
    <Card>
      <dl className="grid grid-cols-3 divide-x divide-ink-100 rtl:divide-x-reverse">
        <div className="px-4 py-3">
          <dt className="text-xs text-ink-500">{t('payments.total_owed')}</dt>
          <dd className="mt-0.5 text-sm font-semibold tabular-nums text-ink-900">
            <bdi>{money(data.outstanding, data.currency_code)}</bdi>
          </dd>
        </div>
        <div className="px-4 py-3">
          <dt className="text-xs text-ink-500">{t('payments.total_overdue')}</dt>
          <dd
            className={cn(
              'mt-0.5 text-sm font-semibold tabular-nums',
              centimes(data.overdue) > 0 ? 'text-danger-700' : 'text-ink-900',
            )}
          >
            <bdi>{money(data.overdue, data.currency_code)}</bdi>
          </dd>
        </div>
        <div className="px-4 py-3">
          <dt className="text-xs text-ink-500">{t('payments.pharmacies_owing')}</dt>
          <dd className="mt-0.5 text-sm font-semibold tabular-nums text-ink-900">
            {data.customers_with_balance}
          </dd>
        </div>
      </dl>
    </Card>
  );
}

function BalanceList({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (balance: ApiCustomerBalance) => void;
}) {
  const { t } = useTranslation();
  const balances = useQuery({
    queryKey: ['receivables-customers'],
    queryFn: () =>
      api.getAt<{ items: ApiCustomerBalance[] }>('/api/v1/receivables/customers', {
        page_size: 100,
      }),
  });

  return (
    <Card>
      <CardHeader title={t('payments.balances')} hint={t('payments.balances_hint')} />
      {balances.isPending ? (
        <LoadingBlock label={t('common.loading')} />
      ) : balances.isError ? (
        <ErrorState
          title={t('payments.error_load')}
          onRetry={() => balances.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : balances.data.items.length === 0 ? (
        <EmptyState title={t('payments.no_balances')} hint={t('payments.no_balances_hint')} />
      ) : (
        <ul className="divide-y divide-ink-100">
          {balances.data.items.map((balance) => (
            <li key={balance.pharmacy_id}>
              <button
                type="button"
                onClick={() => onSelect(balance)}
                aria-current={balance.pharmacy_id === selectedId ? 'true' : undefined}
                className={cn(
                  'flex w-full items-center justify-between gap-3 px-4 py-3 text-start',
                  'hover:bg-ink-50 focus-visible:bg-ink-50 focus-visible:outline-none',
                  balance.pharmacy_id === selectedId && 'bg-brand-50',
                )}
              >
                <span className="min-w-0">
                  <span dir="auto" className="block truncate text-sm font-medium text-ink-900">
                    {balance.pharmacy_name}
                  </span>
                  <span className="code block text-[0.6875rem] text-ink-400">
                    <bdi>{balance.pharmacy_code}</bdi>
                  </span>
                </span>
                <span className="shrink-0 text-end">
                  <span className="block text-sm tabular-nums text-ink-900">
                    <bdi>{money(balance.outstanding, balance.currency_code)}</bdi>
                  </span>
                  {centimes(balance.overdue) > 0 ? (
                    <Badge tone="danger">
                      {t('payments.overdue_amount', {
                        amount: money(balance.overdue, balance.currency_code),
                      })}
                    </Badge>
                  ) : null}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function PaymentForm({
  balance,
  invoices,
  onSaved,
}: {
  balance: ApiCustomerBalance;
  invoices: readonly ApiOpenInvoice[];
  onSaved: (payment: ApiPayment) => void;
}) {
  const { t } = useTranslation();
  const [amountText, setAmountText] = useState('');
  const [method, setMethod] = useState<PaymentMethod>('cheque');
  const [date, setDate] = useState(today);
  const [reference, setReference] = useState('');
  const [note, setNote] = useState('');
  const [split, setSplit] = useState<Record<string, number>>({});
  const [splitTexts, setSplitTexts] = useState<Record<string, string>>({});

  const amount = parseAmount(amountText);
  const problem = amount === null ? null : allocationProblem(amount, split, invoices);
  const credit = amount === null ? 0 : leftOver(amount, split);
  const badRow = Object.entries(splitTexts).some(
    ([, text]) => text.trim() !== '' && parseAmount(text) === null,
  );

  function spread(next: number | null) {
    const filled = next === null ? {} : fillOldestFirst(next, invoices);
    setSplit(filled);
    setSplitTexts(
      Object.fromEntries(Object.entries(filled).map(([id, value]) => [id, fromCentimes(value)])),
    );
  }

  function changeAmount(text: string) {
    setAmountText(text);
    spread(parseAmount(text));
  }

  function changeRow(invoiceId: string, text: string) {
    setSplitTexts((current) => ({ ...current, [invoiceId]: text }));
    const value = text.trim() === '' ? 0 : (parseAmount(text) ?? 0);
    setSplit((current) => ({ ...current, [invoiceId]: value }));
  }

  const save = useMutation({
    mutationFn: () =>
      api.post<ApiPayment>(
        '/api/v1/payments',
        paymentBody({
          pharmacyId: balance.pharmacy_id,
          currency: balance.currency_code,
          amount: amount ?? 0,
          method,
          date,
          reference,
          note,
          split,
        }),
      ),
    onSuccess: (payment) => {
      setAmountText('');
      setReference('');
      setNote('');
      spread(null);
      onSaved(payment);
    },
  });

  const canSave = amount !== null && problem === null && !badRow && !save.isPending && date !== '';

  return (
    <form
      className="space-y-4 p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (canSave) save.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t('payments.amount')} required>
          <Input
            inputMode="decimal"
            value={amountText}
            onChange={(event) => changeAmount(event.target.value)}
            placeholder="0,00"
            aria-invalid={amountText !== '' && amount === null}
          />
        </Field>
        <Field label={t('payments.date')} required>
          <Input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} />
        </Field>
      </div>

      <fieldset>
        <legend className="mb-1.5 text-xs font-medium text-ink-700">{t('payments.method')}</legend>
        <div className="flex flex-wrap gap-2">
          {PAYMENT_METHODS.map((option) => (
            <label
              key={option}
              className={cn(
                'cursor-pointer rounded-lg border px-3 py-1.5 text-sm',
                method === option
                  ? 'border-brand-500 bg-brand-50 text-brand-700'
                  : 'border-ink-200 text-ink-700 hover:bg-ink-50',
              )}
            >
              <input
                type="radio"
                name="payment-method"
                value={option}
                checked={method === option}
                onChange={() => setMethod(option)}
                className="sr-only"
              />
              {t(`payments.method_${option}`)}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t(method === 'cash' ? 'payments.receipt_number' : 'payments.reference')}>
          <Input value={reference} maxLength={120} onChange={(e) => setReference(e.target.value)} />
        </Field>
        <Field label={t('payments.note')}>
          <Input value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
        </Field>
      </div>

      <div>
        <h3 className="text-xs font-semibold text-ink-900">{t('payments.apply_to')}</h3>
        <p className="mt-0.5 text-xs text-ink-500">{t('payments.apply_hint')}</p>
        {invoices.length === 0 ? (
          <p className="mt-2 text-xs text-ink-500">{t('payments.no_open_invoices')}</p>
        ) : (
          <ul className="mt-2 divide-y divide-ink-100 rounded-lg border border-ink-100">
            {invoices.map((invoice) => (
              <li key={invoice.id} className="flex items-center justify-between gap-3 px-3 py-2">
                <div className="min-w-0">
                  <p className="code text-xs font-medium text-ink-900">
                    <bdi>{invoice.invoice_number}</bdi>
                    {invoice.overdue ? (
                      <Badge tone="danger" className="ms-2">
                        {t('payments.overdue')}
                      </Badge>
                    ) : null}
                  </p>
                  <p className="text-[0.6875rem] text-ink-500">
                    {t('payments.invoice_due', {
                      date: isoDate(invoice.due_date),
                      amount: money(invoice.outstanding, invoice.currency_code),
                    })}
                  </p>
                </div>
                <Input
                  inputMode="decimal"
                  aria-label={t('payments.apply_amount', { number: invoice.invoice_number })}
                  className="w-32 shrink-0 text-end tabular-nums"
                  value={splitTexts[invoice.id] ?? ''}
                  onChange={(event) => changeRow(invoice.id, event.target.value)}
                  placeholder="0,00"
                />
              </li>
            ))}
          </ul>
        )}
      </div>

      {problem || badRow ? (
        <p role="alert" className="flex items-start gap-2 text-xs text-danger-700">
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          {t(
            badRow
              ? 'payments.problem_row'
              : problem === 'over_payment'
                ? 'payments.problem_over_payment'
                : 'payments.problem_over_invoice',
          )}
        </p>
      ) : amount !== null && credit > 0 ? (
        <p className="text-xs text-ink-600">
          {t('payments.credit_left', {
            amount: money(fromCentimes(credit), balance.currency_code),
          })}
        </p>
      ) : null}

      {save.isError ? (
        <p role="alert" className="text-xs text-danger-700">
          {signInErrorMessage(save.error, t)}
        </p>
      ) : null}

      <Button type="submit" disabled={!canSave}>
        {save.isPending ? t('payments.saving') : t('payments.save')}
      </Button>
    </form>
  );
}

function RecentPayments({ pharmacyId }: { pharmacyId: string }) {
  const { t } = useTranslation();
  const payments = useQuery({
    queryKey: ['payments', pharmacyId],
    queryFn: () =>
      api.getAt<{ items: ApiPayment[] }>('/api/v1/payments', {
        pharmacy_id: pharmacyId,
        page_size: 10,
      }),
  });
  if (!payments.data || payments.data.items.length === 0) return null;
  return (
    <Card>
      <CardHeader title={t('payments.recent')} />
      <ul className="divide-y divide-ink-100">
        {payments.data.items.map((payment) => (
          <li key={payment.id} className="flex items-start justify-between gap-3 px-4 py-2.5">
            <div className="min-w-0">
              <p className="code text-xs font-medium text-ink-900">
                <bdi>{payment.payment_number}</bdi>
              </p>
              <p className="text-[0.6875rem] text-ink-500">
                {isoDate(payment.payment_date)} · {t(`payments.method_${payment.payment_method}`)}
                {payment.external_reference ? (
                  <>
                    {' · '}
                    <bdi>{payment.external_reference}</bdi>
                  </>
                ) : null}
              </p>
              {payment.allocations.length > 0 ? (
                <p className="text-[0.6875rem] text-ink-500">
                  {t('payments.applied_to', {
                    numbers: payment.allocations.map((item) => item.invoice_number).join(', '),
                  })}
                </p>
              ) : null}
            </div>
            <div className="shrink-0 text-end">
              <p className="text-sm tabular-nums text-ink-900">
                <bdi>{money(payment.amount)}</bdi>
              </p>
              {centimes(payment.amount_unallocated) > 0 ? (
                <Badge tone="warn">
                  {t('payments.credit_badge', { amount: money(payment.amount_unallocated) })}
                </Badge>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function PharmacyPanel({ balance, onBack }: { balance: ApiCustomerBalance; onBack: () => void }) {
  const { t } = useTranslation();
  const session = useSession();
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState<ApiPayment | null>(null);
  const invoicesQuery = useQuery({
    queryKey: ['payment-invoices', balance.pharmacy_id],
    queryFn: () =>
      api.getAt<{ items: ApiOpenInvoice[] }>('/api/v1/invoices', {
        pharmacy_id: balance.pharmacy_id,
        page_size: 100,
      }),
  });
  const invoices = useMemo(
    () => openInvoices(invoicesQuery.data?.items ?? []),
    [invoicesQuery.data],
  );

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline lg:hidden"
      >
        <ChevronLeft className="flip-rtl size-3.5" aria-hidden />
        {t('payments.back_to_list')}
      </button>
      <Card>
        <CardHeader
          title={<span dir="auto">{balance.pharmacy_name}</span>}
          hint={t('payments.pharmacy_owes', {
            amount: money(balance.outstanding, balance.currency_code),
            invoices: balance.open_invoice_count,
          })}
        />
        {saved ? (
          <p
            role="status"
            className="mx-4 mt-4 flex items-start gap-2 rounded-lg bg-accent-100 px-3 py-2 text-xs text-accent-700"
          >
            <CircleCheck className="mt-px size-3.5 shrink-0" aria-hidden />
            {t('payments.saved', { number: saved.payment_number })}
          </p>
        ) : null}
        {invoicesQuery.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : invoicesQuery.isError ? (
          <ErrorState
            title={t('payments.error_load')}
            onRetry={() => invoicesQuery.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : can(session, 'payments.manage') ? (
          <PaymentForm
            key={balance.pharmacy_id}
            balance={balance}
            invoices={invoices}
            onSaved={(payment) => {
              setSaved(payment);
              for (const key of [
                ['payment-invoices', balance.pharmacy_id],
                ['payments', balance.pharmacy_id],
                ['receivables-customers'],
                ['receivables-summary'],
              ]) {
                void queryClient.invalidateQueries({ queryKey: key });
              }
            }}
          />
        ) : (
          <p className="p-4 text-xs text-ink-500">{t('payments.read_only')}</p>
        )}
      </Card>
      <RecentPayments pharmacyId={balance.pharmacy_id} />
    </div>
  );
}

export function PaymentsPage() {
  const session = useSession();
  const [selected, setSelected] = useState<ApiCustomerBalance | null>(null);
  return (
    <div className="space-y-4">
      {can(session, 'receivables.read') ? <Summary /> : null}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <div className={cn(selected && 'hidden lg:block')}>
          <BalanceList selectedId={selected?.pharmacy_id ?? null} onSelect={setSelected} />
        </div>
        {selected ? (
          <PharmacyPanel
            key={selected.pharmacy_id}
            balance={selected}
            onBack={() => setSelected(null)}
          />
        ) : null}
      </div>
    </div>
  );
}
