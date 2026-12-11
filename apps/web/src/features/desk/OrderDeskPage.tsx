import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, Loader2, Phone, Plus, Printer, TriangleAlert } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';

import { cn } from '../../lib/cn';
import { money, qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { DeskInvoice, type ApiDeskInvoice } from './DeskInvoice';
import { deskErrorMessage } from './desk-errors';
import {
  DeliveryProofForm,
  type ProofInput,
  emptyProof,
  proofPayload,
  useProofLines,
} from './DeliveryProof';
import {
  type ApiDeliveryPage,
  type ApiOrder,
  type ApiOrderPage,
  toDeskDelivery,
  toDeskOrder,
} from './adapters';
import {
  type DeskOrder,
  canFillInFull,
  isFinished,
  nextStep,
  orderAge,
  shortLines,
  sortQueue,
} from './desk-data';

/**
 * The order desk.
 *
 * Someone here is on the telephone while they use this, so the screen is
 * built around the two questions a pharmacist actually asks: where is my
 * order, and can you fill it. Everything else is one button — the next
 * step in the chain, and only that one, because offering all seven is how
 * an order gets dispatched before it is picked.
 */

/** Statuses worth separating in a queue; the rest are "in progress". */
const TABS = [
  { key: 'open', label: 'desk.tab_open', statuses: null },
  { key: 'submitted', label: 'desk.tab_new', statuses: 'submitted' },
  { key: 'delivered', label: 'desk.tab_done', statuses: 'delivered' },
] as const;

function StatusDot({ order }: { order: DeskOrder }) {
  const tone = isFinished(order)
    ? 'bg-accent-600'
    : order.status === 'submitted'
      ? 'bg-warn-500'
      : 'bg-brand-500';
  return <span className={cn('size-1.5 shrink-0 rounded-full', tone)} aria-hidden />;
}

function QueueRow({
  order,
  now,
  selected,
  onSelect,
}: {
  order: DeskOrder;
  now: number;
  selected: boolean;
  onSelect: () => void;
}) {
  const { t } = useTranslation();
  const short = !canFillInFull(order);
  const hours = orderAge(order, now);
  return (
    <li className="relative">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={cn(
          'w-full py-2.5 ps-5 pe-3 text-start transition-colors',
          selected ? 'bg-brand-50' : 'hover:bg-ink-50',
        )}
      >
        <span
          className={cn(
            'absolute inset-y-0 start-0 w-[3px]',
            short ? 'bg-sev-critical' : hours >= 24 ? 'bg-warn-500' : 'bg-ink-200',
          )}
          aria-hidden
        />
        <span className="flex items-baseline gap-2.5">
          <span className="code shrink-0 text-[0.6875rem] text-ink-400">
            <bdi>{order.orderNumber}</bdi>
          </span>
          <span dir="auto" className="min-w-0 flex-1 truncate text-sm font-medium text-ink-900">
            {order.pharmacyName}
          </span>
          <StatusDot order={order} />
        </span>
        <span className="mt-0.5 flex items-center gap-3 text-[0.6875rem] text-ink-400">
          <span className="tabular-nums">
            <bdi>{money(order.grandTotal)}</bdi>
          </span>
          <span className={cn('tabular-nums', hours >= 24 && 'font-medium text-warn-700')}>
            <bdi>
              {hours} {t('common.unit_hour')}
            </bdi>
          </span>
          {short ? <span className="font-medium text-sev-critical">{t('desk.short')}</span> : null}
        </span>
      </button>
    </li>
  );
}

export function OrderDeskPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const now = useMemo(() => Date.now(), []);
  const [tab, setTab] = useState<(typeof TABS)[number]['key']>('open');
  // An order just placed from the new-order screen opens selected.
  const [params] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(() => params.get('order'));
  const [failure, setFailure] = useState<string | null>(null);
  const [vehicleId, setVehicleId] = useState<string | null>(null);
  const [proof, setProof] = useState<ProofInput>(emptyProof);

  const ordersQuery = useQuery({
    queryKey: ['desk', 'orders', tab],
    queryFn: () =>
      api.get('/api/v1/orders', {
        page: 1,
        page_size: 50,
        status: TABS.find((item) => item.key === tab)?.statuses ?? undefined,
      }),
  });

  // Deliveries are listed once and matched by order, rather than fetched
  // per row: a queue of fifty would otherwise be fifty round trips.
  const deliveriesQuery = useQuery({
    queryKey: ['desk', 'deliveries'],
    queryFn: () => api.get('/api/v1/deliveries', { page: 1, page_size: 100 }),
  });

  // Picking needs somewhere to pick from, dispatching needs something to
  // go on. Both are small lists that rarely change.
  const warehousesQuery = useQuery({
    queryKey: ['desk', 'warehouses'],
    queryFn: () => api.get('/api/v1/warehouses', { page: 1, page_size: 20 }),
  });
  const vehiclesQuery = useQuery({
    queryKey: ['desk', 'vehicles'],
    queryFn: () => api.get('/api/v1/vehicles', { page: 1, page_size: 50 }),
  });

  const orders = useMemo(
    () =>
      sortQueue(
        ((ordersQuery.data as ApiOrderPage | undefined)?.items ?? []).map((row) =>
          toDeskOrder(row as ApiOrder),
        ),
      ),
    [ordersQuery.data],
  );

  const deliveries = useMemo(
    () => ((deliveriesQuery.data as ApiDeliveryPage | undefined)?.items ?? []).map(toDeskDelivery),
    [deliveriesQuery.data],
  );

  const selected = orders.find((item) => item.id === selectedId) ?? orders[0] ?? null;
  const delivery = selected
    ? (deliveries.find((item) => item.orderId === selected.id) ?? null)
    : null;
  const step = selected ? nextStep(selected, delivery) : null;

  // One invoice per order, by unique constraint, so this answers whether
  // there is a facture to print and which one. Asked only once an order is
  // selected, because the queue does not need it.
  const invoiceQuery = useQuery({
    queryKey: ['desk-invoice', selected?.id],
    queryFn: () =>
      api.getAt<{ items: ApiDeskInvoice[] }>('/api/v1/invoices', {
        order_id: selected!.id,
        page_size: 1,
      }),
    enabled: Boolean(selected),
  });
  const invoice = invoiceQuery.data?.items[0] ?? null;
  const invoiceId = invoice?.id ?? null;

  // The count at the door is only fetched when it is about to be taken.
  const { lines: proofLines, loading: proofLoading } = useProofLines(
    selected?.id ?? null,
    step?.verb === 'deliver',
  );

  const warehouseId = ((warehousesQuery.data as { items?: { id: string }[] } | undefined)?.items ??
    [])[0]?.id;

  // Only vans that are actually available: the server refuses the rest,
  // and offering one that will be refused wastes the desk's time.
  const vehicles = (
    (
      vehiclesQuery.data as
        { items?: { id: string; vehicle_code: string; status: string }[] } | undefined
    )?.items ?? []
  ).filter((item) => item.status === 'available');
  const chosenVehicle = vehicleId ?? vehicles[0]?.id ?? null;

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ['desk'] });
    await queryClient.invalidateQueries({ queryKey: ['actions'] });
  }

  const advance = useMutation({
    mutationFn: async () => {
      if (!selected || !step) return;
      const order = selected.id;
      switch (step.verb) {
        case 'confirm':
          return api.post(`/api/v1/orders/${order}/confirm`);
        case 'allocate':
          return api.post(`/api/v1/orders/${order}/allocate`);
        case 'fulfill':
          return api.post(`/api/v1/orders/${order}/fulfill`, { warehouse_id: warehouseId });
        case 'plan_delivery': {
          // A delivery is built on the pick, so the pick has to be found.
          const page = (await api.get('/api/v1/fulfillments', {
            page: 1,
            page_size: 50,
          })) as { items?: { id: string; order_id: string; status: string }[] };
          const pick = (page.items ?? []).find(
            (item) => item.order_id === order && item.status !== 'cancelled',
          );
          if (!pick) throw new Error(t('desk.no_fulfillment'));
          return api.post('/api/v1/deliveries', { fulfillment_id: pick.id });
        }
        case 'assign_vehicle':
          return api.patch(`/api/v1/deliveries/${delivery!.id}`, {
            vehicle_id: chosenVehicle,
          });
        case 'ready':
          return api.post(`/api/v1/deliveries/${delivery!.id}/ready`);
        case 'dispatch':
          return api.post(`/api/v1/deliveries/${delivery!.id}/dispatch`);
        case 'deliver': {
          // The count first, then the delivery closes. In that order: a
          // delivery marked done with no count bills what was picked,
          // and a short delivery becomes an argument a month later.
          if (proofLines.length > 0) {
            await api.post(`/api/v1/deliveries/${delivery!.id}/proof`, proofPayload(proof));
          }
          return api.post(`/api/v1/deliveries/${delivery!.id}/deliver`);
        }
      }
    },
    onSuccess: async () => {
      setFailure(null);
      setProof(emptyProof());
      await refresh();
    },
    onError: (error) => setFailure(deskErrorMessage(error, t)),
  });

  /** The error-reporting the desk asked for: it becomes an owned action. */
  const report = useMutation({
    mutationFn: (title: string) =>
      api.post('/api/v1/actions', {
        trigger_code: 'desk.staff_reported_error',
        title,
        source_type: 'sales_order',
        source_id: selected?.id,
        dedupe_key: `desk:${selected?.id}:${Date.now()}`,
      }),
    onSuccess: async () => {
      setFailure(null);
      await refresh();
    },
    onError: (error) => setFailure(deskErrorMessage(error, t)),
  });

  if (ordersQuery.isPending) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  if (ordersQuery.error) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
        <p dir="auto" className="mt-1 text-xs text-ink-500">
          {deskErrorMessage(ordersQuery.error, t)}
        </p>
      </div>
    );
  }

  const busy = advance.isPending || report.isPending;

  return (
    <div className="grid gap-4 lg:grid-cols-[23rem_1fr]">
      <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
        <header className="border-b border-ink-100 px-5 py-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-ink-900">{t('desk.queue')}</h2>
            <Link
              to="/orders/new"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-navy-950 px-3 text-xs font-medium text-white hover:bg-navy-800"
            >
              <Plus className="size-3.5" aria-hidden />
              {t('desk.new_order')}
            </Link>
          </div>
          <div className="mt-2.5 flex gap-1">
            {TABS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  setTab(item.key);
                  setSelectedId(null);
                }}
                aria-pressed={tab === item.key}
                className={cn(
                  'rounded-lg px-2.5 py-1 text-xs font-medium transition-colors',
                  tab === item.key
                    ? 'bg-navy-950 text-white'
                    : 'bg-ink-50 text-ink-600 hover:bg-ink-100',
                )}
              >
                {t(item.label)}
              </button>
            ))}
          </div>
        </header>
        {orders.length === 0 ? (
          <p className="px-5 py-14 text-center text-xs text-ink-400">{t('desk.empty')}</p>
        ) : (
          <ul className="divide-y divide-ink-100">
            {orders.map((item) => (
              <QueueRow
                key={item.id}
                order={item}
                now={now}
                selected={item.id === selected?.id}
                onSelect={() => {
                  setSelectedId(item.id);
                  setFailure(null);
                }}
              />
            ))}
          </ul>
        )}
      </section>

      {selected ? (
        <div className="space-y-4">
          <section className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="code text-[0.6875rem] text-ink-400">
                  <bdi>{selected.orderNumber}</bdi>
                  {selected.customerReference ? (
                    <>
                      {' · '}
                      <bdi>{selected.customerReference}</bdi>
                    </>
                  ) : null}
                </p>
                <h2 dir="auto" className="mt-0.5 text-base font-semibold text-ink-900">
                  {selected.pharmacyName}
                </h2>
                <p className="code mt-0.5 text-[0.6875rem] text-ink-400">
                  <bdi>{selected.pharmacyCode}</bdi>
                </p>
              </div>
              <p className="text-end">
                <span className="block text-lg font-semibold text-ink-900 tabular-nums">
                  <bdi>{money(selected.grandTotal)}</bdi>
                </span>
                <span className="block text-[0.6875rem] text-ink-400">
                  {t(`status.${selected.status}`, { defaultValue: selected.status })}
                </span>
              </p>
            </div>

            <table className="mt-4 w-full text-xs">
              <thead>
                <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                  <th className="pb-1.5 text-start font-medium">{t('desk.col_product')}</th>
                  <th className="pb-1.5 text-end font-medium">{t('desk.col_ordered')}</th>
                  <th className="pb-1.5 text-end font-medium">{t('desk.col_available')}</th>
                  <th className="pb-1.5 text-end font-medium">{t('desk.col_total')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {selected.lines.map((row) => {
                  const short = row.available !== null && row.available < row.requested;
                  return (
                    <tr key={row.id}>
                      <td className="py-2">
                        <span dir="auto" className="block text-ink-900">
                          {row.productName}
                        </span>
                        <span className="code block text-[0.625rem] text-ink-400">
                          <bdi>{row.productCode}</bdi>
                        </span>
                      </td>
                      <td className="py-2 text-end tabular-nums">
                        <bdi>{qty(row.requested)}</bdi>
                      </td>
                      <td
                        className={cn(
                          'py-2 text-end tabular-nums',
                          short ? 'font-semibold text-sev-critical' : 'text-ink-600',
                        )}
                      >
                        <bdi>{row.available === null ? '—' : qty(row.available)}</bdi>
                      </td>
                      <td className="py-2 text-end tabular-nums">
                        <bdi>{money(row.lineTotal)}</bdi>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {/* The answer to the first question on the telephone. */}
            {!canFillInFull(selected) ? (
              <p className="mt-3 flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-xs text-danger-700">
                <Phone className="mt-px size-3.5 shrink-0" aria-hidden />
                <span>
                  {t('desk.short_warning', { count: shortLines(selected).length })}{' '}
                  {shortLines(selected)
                    .map((entry) => `${entry.line.productName} (−${entry.short})`)
                    .join(' · ')}
                </span>
              </p>
            ) : null}
          </section>

          <section
            className={cn(
              'rounded-(--radius-card) p-5 shadow-(--shadow-card)',
              step ? 'bg-white' : 'bg-accent-50 ring-1 ring-accent-200',
            )}
          >
            <h3 className="text-xs font-semibold text-ink-900">{t('desk.next')}</h3>
            {step ? (
              <>
                <p className="mt-1 text-xs text-ink-500">{t(step.hint)}</p>
                {delivery ? (
                  <p className="code mt-2 text-[0.6875rem] text-ink-400">
                    <bdi>{delivery.deliveryNumber}</bdi>
                    {delivery.vehicleCode ? (
                      <>
                        {' · '}
                        <bdi>{delivery.vehicleCode}</bdi>
                      </>
                    ) : null}
                  </p>
                ) : null}
                {step.needsWarehouse && !warehouseId ? (
                  <p className="mt-2 flex items-start gap-2 text-[0.6875rem] text-warn-700">
                    <TriangleAlert className="mt-px size-3 shrink-0" aria-hidden />
                    {t('desk.no_warehouse')}
                  </p>
                ) : null}
                {step.verb === 'deliver' ? (
                  <DeliveryProofForm
                    lines={proofLines}
                    loading={proofLoading}
                    value={proof}
                    onChange={setProof}
                  />
                ) : null}
                {step.needsVehicle ? (
                  vehicles.length === 0 ? (
                    <p className="mt-2 flex items-start gap-2 text-[0.6875rem] text-warn-700">
                      <TriangleAlert className="mt-px size-3 shrink-0" aria-hidden />
                      {t('desk.no_vehicle')}
                    </p>
                  ) : (
                    <label className="mt-3 block">
                      <span className="mb-1 block text-[0.6875rem] text-ink-500">
                        {t('desk.vehicle')}
                      </span>
                      <select
                        value={chosenVehicle ?? ''}
                        onChange={(event) => setVehicleId(event.target.value)}
                        className="w-full max-w-xs rounded-lg border border-ink-300 bg-white px-3 py-2 text-xs text-ink-900 focus:outline-2 focus:outline-brand-600"
                      >
                        {vehicles.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.vehicle_code}
                          </option>
                        ))}
                      </select>
                    </label>
                  )
                ) : null}
              </>
            ) : (
              <p className="mt-1 text-xs text-accent-700">{t('desk.nothing_to_do')}</p>
            )}

            {failure ? (
              <p
                role="alert"
                dir="auto"
                className="mt-3 flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-[0.6875rem] text-danger-700"
              >
                <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                {failure}
              </p>
            ) : null}

            <div className="mt-4 flex flex-wrap gap-2">
              {step ? (
                <Button
                  size="md"
                  variant="primary"
                  disabled={
                    busy ||
                    (step.needsWarehouse && !warehouseId) ||
                    (step.needsVehicle && !chosenVehicle) ||
                    (step.verb === 'deliver' &&
                      proofLines.length > 0 &&
                      proof.receivedBy.trim().length < 2)
                  }
                  onClick={() => advance.mutate()}
                >
                  {advance.isPending ? (
                    <Loader2 className="size-4 animate-spin" aria-hidden />
                  ) : (
                    <ChevronLeft className="flip-rtl size-4" aria-hidden />
                  )}
                  {t(step.label)}
                </Button>
              ) : null}
              {/* Anything wrong that the chain has no step for becomes an
                  action with an owner, rather than a note nobody reads. */}
              <Button
                size="md"
                variant="secondary"
                disabled={busy}
                onClick={() =>
                  report.mutate(
                    t('desk.report_title', {
                      order: selected.orderNumber,
                      pharmacy: selected.pharmacyName,
                    }),
                  )
                }
              >
                {t('desk.report')}
              </Button>
            </div>

            {invoiceQuery.isSuccess ? <DeskInvoice order={selected} invoice={invoice} /> : null}

            {/* The paperwork that goes with the van, and the one the
                pharmacist rings up asking for. Both open on their own page,
                because a document with a nav rail printed down the side of
                it is not a document. */}
            {delivery || invoiceId ? (
              <div className="mt-3 flex flex-wrap gap-4 border-t border-ink-200 pt-3">
                {delivery ? (
                  <Link
                    to={`/print/deliveries/${delivery.id}`}
                    target="_blank"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-700 hover:underline"
                  >
                    <Printer className="size-3.5" aria-hidden />
                    {t('print.print_note')}
                  </Link>
                ) : null}
                {invoiceId ? (
                  <Link
                    to={`/print/invoices/${invoiceId}`}
                    target="_blank"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-700 hover:underline"
                  >
                    <Printer className="size-3.5" aria-hidden />
                    {t('print.print_invoice')}
                  </Link>
                ) : null}
              </div>
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
