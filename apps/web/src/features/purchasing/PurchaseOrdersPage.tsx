import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, CircleCheck, Plus, Trash2, TriangleAlert } from 'lucide-react';
import { Link } from 'react-router-dom';

import { cn } from '../../lib/cn';
import { isoDate, money, qty } from '../../lib/format';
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
  type Tone,
} from '../../components/ui/primitives';
import { type ComboOption, Combobox } from '../../components/ui/Combobox';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import type { Page } from '../admin/admin-data';
import type { ApiDepot, ApiLocation } from '../admin/depot-data';
import type { ApiSupplier } from '../parties/party-data';
import { purchasingErrorMessage } from './purchase-errors';
import {
  type ApiPurchaseOrder,
  type ArrivalLine,
  type Delivery,
  type OrderDraft,
  type PurchaseStatus,
  type Stage,
  STAGES,
  arrivalLines,
  deliveryBody,
  deliveryProblem,
  draftFromOrder,
  draftProblem,
  draftTotal,
  nextSteps,
  orderBody,
  parseCost,
  parseUnits,
  stageOf,
  updateBody,
  waitsOnSomeoneElse,
} from './purchase-data';

/**
 * Ordering from suppliers. Someone raises an order for products the
 * supplier is linked to, at the supplier's price before tax, and sends it
 * for approval. Someone else approves it: the server refuses the person who
 * raised it, so one pair of hands never both orders and signs off. When the
 * goods arrive, each product's lot and expiry are recorded and the stock
 * lands in quarantine until Quality releases it.
 */

const STATUS_TONE: Record<PurchaseStatus, Tone> = {
  draft: 'neutral',
  submitted: 'warn',
  approved: 'brand',
  partially_received: 'brand',
  received: 'success',
  cancelled: 'neutral',
};

const ORDERS_KEY = ['purchase-orders'];

function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function newKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `rcv-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

function Notice({ tone, children }: { tone: 'ok' | 'bad'; children: React.ReactNode }) {
  return (
    <p
      role={tone === 'ok' ? 'status' : 'alert'}
      dir="auto"
      className={cn(
        'mx-4 my-3 flex items-start gap-2 rounded-lg px-3 py-2 text-xs',
        tone === 'ok' ? 'bg-accent-100 text-accent-700' : 'bg-danger-100 text-danger-700',
      )}
    >
      {tone === 'ok' ? (
        <CircleCheck className="mt-px size-3.5 shrink-0" aria-hidden />
      ) : (
        <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
      )}
      <span>{children}</span>
    </p>
  );
}

/* ------------------------------------------------------------ the list */

function OrderList({
  orders,
  stage,
  onStage,
  selectedId,
  onSelect,
}: {
  orders: ApiPurchaseOrder[];
  stage: Stage;
  onStage: (stage: Stage) => void;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const { t } = useTranslation();
  const counts = useMemo(() => {
    const result: Record<Stage, number> = { draft: 0, waiting: 0, to_receive: 0, done: 0 };
    for (const order of orders) result[stageOf(order.status)] += 1;
    return result;
  }, [orders]);
  const shown = orders.filter((order) => stageOf(order.status) === stage);
  return (
    <Card>
      <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-ink-100 p-2">
        {STAGES.map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={item === stage}
            onClick={() => onStage(item)}
            className={cn(
              'shrink-0 rounded-md px-2.5 py-1 text-xs font-medium',
              item === stage ? 'bg-brand-50 text-brand-700' : 'text-ink-600 hover:bg-ink-50',
            )}
          >
            {t(`purchasing.stage_${item}`)} <span className="tabular-nums">{counts[item]}</span>
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <EmptyState title={t(`purchasing.empty_${stage}`)} />
      ) : (
        <ul className="divide-y divide-ink-100">
          {shown.map((order) => (
            <li key={order.id}>
              <button
                type="button"
                onClick={() => onSelect(order.id)}
                className={cn(
                  'flex w-full items-start justify-between gap-3 px-4 py-3 text-start hover:bg-ink-50',
                  order.id === selectedId && 'bg-brand-50/60',
                )}
              >
                <span className="min-w-0">
                  <span className="block text-sm font-medium text-ink-900">
                    <bdi>{order.po_number}</bdi>
                  </span>
                  <span dir="auto" className="block truncate text-xs text-ink-500">
                    {order.supplier_name}
                  </span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1">
                  <Badge tone={STATUS_TONE[order.status]}>
                    {t(`purchasing.status_${order.status}`)}
                  </Badge>
                  <span className="text-xs tabular-nums text-ink-600">
                    <bdi>{money(order.subtotal, order.currency_code)}</bdi>
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/* ------------------------------------------------------ raising an order */

type LinkedProduct = { id: string; product_code: string; commercial_name: string };

function OrderForm({
  order,
  onSaved,
  onBack,
}: {
  order: ApiPurchaseOrder | null;
  onSaved: (order: ApiPurchaseOrder) => void;
  onBack: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<OrderDraft>(() =>
    order
      ? draftFromOrder(order)
      : { supplierId: '', expectedDate: '', supplierReference: '', note: '', lines: [] },
  );
  const [supplier, setSupplier] = useState<ComboOption | null>(
    order
      ? { value: order.supplier_id, label: order.supplier_name, hint: order.supplier_code }
      : null,
  );
  const [pick, setPick] = useState('');
  const [failure, setFailure] = useState<string | null>(null);

  const linked = useQuery({
    queryKey: ['supplier-products', draft.supplierId],
    enabled: Boolean(draft.supplierId),
    queryFn: () => api.getAt<LinkedProduct[]>(`/api/v1/suppliers/${draft.supplierId}/products`),
  });
  const onOrder = new Set(draft.lines.map((line) => line.productId));
  const choices = (linked.data ?? []).filter((product) => !onOrder.has(product.id));

  const searchSuppliers = useCallback(async (query: string): Promise<ComboOption[]> => {
    const page = await api.getAt<Page<ApiSupplier>>('/api/v1/suppliers', {
      search: query.trim() || undefined,
      status: 'active',
      page_size: 20,
    });
    return page.items.map((item) => ({
      value: item.id,
      label: item.display_name ?? item.legal_name,
      hint: item.supplier_code,
    }));
  }, []);

  const save = useMutation({
    mutationFn: async (send: boolean) => {
      let saved = order
        ? await api.patch<ApiPurchaseOrder>(
            `/api/v1/purchase-orders/${order.id}`,
            updateBody(draft),
          )
        : await api.post<ApiPurchaseOrder>('/api/v1/purchase-orders', orderBody(draft));
      if (send) {
        saved = await api.post<ApiPurchaseOrder>(`/api/v1/purchase-orders/${saved.id}/submit`, {});
      }
      return saved;
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: ORDERS_KEY });
      queryClient.setQueryData(['purchase-order', saved.id], saved);
      onSaved(saved);
    },
    onError: (error) => setFailure(purchasingErrorMessage(error, t)),
  });

  const problem = draftProblem(draft);
  const setLine = (productId: string, patch: Partial<OrderDraft['lines'][number]>) =>
    setDraft((current) => ({
      ...current,
      lines: current.lines.map((line) =>
        line.productId === productId ? { ...line, ...patch } : line,
      ),
    }));

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="flip-rtl size-3.5" aria-hidden />
        {t('purchasing.back_to_list')}
      </button>
      <Card>
        <CardHeader
          title={
            order
              ? t('purchasing.edit_title', { number: order.po_number })
              : t('purchasing.new_title')
          }
          hint={t('purchasing.new_hint')}
        />
        <div className="grid gap-3 p-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label={t('purchasing.supplier')} required>
              <Combobox
                value={supplier}
                disabled={Boolean(order)}
                onChange={(option) => {
                  setSupplier(option);
                  setPick('');
                  setDraft((current) => ({
                    ...current,
                    supplierId: option?.value ?? '',
                    lines: [],
                  }));
                }}
                onSearch={searchSuppliers}
                placeholder={t('purchasing.supplier_search')}
                emptyLabel={t('parties.none_match')}
              />
            </Field>
          </div>
          <Field label={t('purchasing.expected_date')}>
            <Input
              type="date"
              min={today()}
              value={draft.expectedDate}
              onChange={(event) => setDraft({ ...draft, expectedDate: event.target.value })}
            />
          </Field>
          <Field label={t('purchasing.supplier_reference')}>
            <Input
              dir="auto"
              maxLength={120}
              value={draft.supplierReference}
              onChange={(event) => setDraft({ ...draft, supplierReference: event.target.value })}
            />
          </Field>
          <div className="sm:col-span-2">
            <Field label={t('purchasing.note')}>
              <Input
                dir="auto"
                maxLength={1000}
                value={draft.note}
                onChange={(event) => setDraft({ ...draft, note: event.target.value })}
              />
            </Field>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader title={t('purchasing.products')} hint={t('purchasing.products_hint')} />
        {draft.supplierId ? (
          <div className="flex flex-wrap items-end gap-2 border-b border-ink-100 p-4">
            {linked.isPending ? (
              <p className="text-xs text-ink-500">{t('common.loading')}</p>
            ) : (linked.data ?? []).length === 0 ? (
              <p className="text-xs text-warn-700">
                {t('purchasing.no_linked_products')}{' '}
                <Link to="/products" className="font-medium underline">
                  {t('purchasing.open_products')}
                </Link>
              </p>
            ) : (
              <>
                <label className="min-w-0 flex-1">
                  <span className="mb-1 block text-xs font-medium text-ink-600">
                    {t('purchasing.add_product')}
                  </span>
                  <select
                    value={pick}
                    onChange={(event) => setPick(event.target.value)}
                    className="h-9 w-full rounded-lg bg-white px-2 text-sm ring-1 ring-ink-200"
                  >
                    <option value="">{t('purchasing.choose_product')}</option>
                    {choices.map((product) => (
                      <option key={product.id} value={product.id}>
                        {product.product_code} · {product.commercial_name}
                      </option>
                    ))}
                  </select>
                </label>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={!pick}
                  onClick={() => {
                    const product = choices.find((item) => item.id === pick);
                    if (!product) return;
                    setDraft((current) => ({
                      ...current,
                      lines: [
                        ...current.lines,
                        {
                          productId: product.id,
                          productCode: product.product_code,
                          productName: product.commercial_name,
                          quantity: '',
                          unitCost: '',
                        },
                      ],
                    }));
                    setPick('');
                  }}
                >
                  <Plus className="size-4" aria-hidden />
                  {t('purchasing.add')}
                </Button>
              </>
            )}
          </div>
        ) : null}
        {draft.lines.length === 0 ? (
          <p className="px-4 py-8 text-center text-xs text-ink-400">{t('purchasing.no_lines')}</p>
        ) : (
          <ul className="divide-y divide-ink-100">
            {draft.lines.map((line) => {
              const units = parseUnits(line.quantity);
              const cost = parseCost(line.unitCost);
              return (
                <li
                  key={line.productId}
                  className="grid gap-2 px-4 py-3 sm:grid-cols-[1fr_7rem_9rem_auto]"
                >
                  <div className="min-w-0 self-center">
                    <p dir="auto" className="truncate text-sm text-ink-900">
                      {line.productName}
                    </p>
                    <p className="text-xs text-ink-500">
                      <bdi>{line.productCode}</bdi>
                      {units !== null && cost !== null ? (
                        <>
                          {' · '}
                          <bdi>{money((units * Number(cost)).toFixed(2))}</bdi>
                        </>
                      ) : null}
                    </p>
                  </div>
                  <Field label={t('purchasing.quantity')}>
                    <Input
                      inputMode="numeric"
                      value={line.quantity}
                      aria-invalid={line.quantity !== '' && units === null}
                      onChange={(event) =>
                        setLine(line.productId, { quantity: event.target.value })
                      }
                    />
                  </Field>
                  <Field label={t('purchasing.unit_cost_ht')}>
                    <Input
                      inputMode="decimal"
                      value={line.unitCost}
                      aria-invalid={line.unitCost !== '' && cost === null}
                      onChange={(event) =>
                        setLine(line.productId, { unitCost: event.target.value })
                      }
                    />
                  </Field>
                  <button
                    type="button"
                    aria-label={t('purchasing.remove_line', { name: line.productName })}
                    onClick={() =>
                      setDraft((current) => ({
                        ...current,
                        lines: current.lines.filter((item) => item.productId !== line.productId),
                      }))
                    }
                    className="self-end rounded-md p-2 text-ink-400 hover:bg-ink-100 hover:text-danger-700"
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 px-4 py-3">
          <p className="text-sm">
            <span className="text-ink-500">{t('purchasing.total_ht')} </span>
            <span className="font-semibold tabular-nums text-ink-900">
              <bdi>{money(draftTotal(draft.lines))}</bdi>
            </span>
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              disabled={problem !== null || save.isPending}
              onClick={() => {
                setFailure(null);
                save.mutate(false);
              }}
            >
              {t('purchasing.save_draft')}
            </Button>
            <Button
              type="button"
              loading={save.isPending}
              disabled={problem !== null}
              onClick={() => {
                setFailure(null);
                save.mutate(true);
              }}
            >
              {t('purchasing.send_for_approval')}
            </Button>
          </div>
        </div>
        <p className="px-4 pb-3 text-[0.6875rem] text-ink-500">{t('purchasing.no_tax_note')}</p>
        {problem === 'bad_line' ? (
          <p className="px-4 pb-3 text-xs text-warn-700">{t('purchasing.problem_bad_line')}</p>
        ) : null}
        {failure ? <Notice tone="bad">{failure}</Notice> : null}
      </Card>
    </div>
  );
}

/* --------------------------------------------------------- receiving */

function ReceiveForm({
  order,
  onReceived,
}: {
  order: ApiPurchaseOrder;
  onReceived: (number: string) => void;
}) {
  const { t } = useTranslation();
  const session = useSession();
  const queryClient = useQueryClient();
  const [key, setKey] = useState(newKey);
  const [failure, setFailure] = useState<string | null>(null);
  const [delivery, setDelivery] = useState<Delivery>(() => ({
    warehouseId: '',
    locationId: '',
    receivedDate: today(),
    documentReference: '',
    lines: arrivalLines(order),
  }));
  const seeDepots = can(session, 'warehouses.read');
  const depots = useQuery({
    queryKey: ['depots', 'active'],
    enabled: seeDepots,
    queryFn: () =>
      api.getAt<Page<ApiDepot>>('/api/v1/warehouses', { status: 'active', page_size: 100 }),
  });
  const locations = useQuery({
    queryKey: ['depot-locations', delivery.warehouseId],
    enabled: seeDepots && Boolean(delivery.warehouseId),
    queryFn: () =>
      api.getAt<Page<ApiLocation>>(`/api/v1/warehouses/${delivery.warehouseId}/locations`, {
        page_size: 100,
      }),
  });
  const shelves = (locations.data?.items ?? []).filter((item) => item.status === 'active');

  const receive = useMutation({
    mutationFn: () =>
      api.post<{ receipt_number: string }>(
        `/api/v1/purchase-orders/${order.id}/deliveries`,
        deliveryBody(delivery, key),
      ),
    onSuccess: async (receipt) => {
      setKey(newKey());
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
        queryClient.invalidateQueries({ queryKey: ['purchase-order', order.id] }),
      ]);
      onReceived(receipt.receipt_number);
    },
    onError: (error) => setFailure(purchasingErrorMessage(error, t)),
  });

  if (!seeDepots) {
    return <p className="p-4 text-xs text-warn-700">{t('purchasing.need_depots')}</p>;
  }
  const problem = deliveryProblem(delivery, order, today());
  const byId = new Map(order.lines.map((line) => [line.id, line]));
  const setLine = (lineId: string, patch: Partial<ArrivalLine>) =>
    setDelivery((current) => ({
      ...current,
      lines: current.lines.map((line) => (line.lineId === lineId ? { ...line, ...patch } : line)),
    }));

  return (
    <div className="border-t border-ink-100">
      <h3 className="px-4 pt-4 text-sm font-semibold text-ink-900">
        {t('purchasing.receive_title')}
      </h3>
      <p className="px-4 text-xs text-ink-500">{t('purchasing.receive_hint')}</p>
      <div className="grid gap-3 p-4 sm:grid-cols-2">
        <Field label={t('purchasing.depot')} required>
          <select
            value={delivery.warehouseId}
            onChange={(event) =>
              setDelivery({ ...delivery, warehouseId: event.target.value, locationId: '' })
            }
            className="h-9 w-full rounded-lg bg-white px-2 text-sm ring-1 ring-ink-200"
          >
            <option value="">{t('purchasing.choose_depot')}</option>
            {(depots.data?.items ?? []).map((depot) => (
              <option key={depot.id} value={depot.id}>
                {depot.warehouse_code} · {depot.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('purchasing.location')} required>
          <select
            value={delivery.locationId}
            disabled={!delivery.warehouseId}
            onChange={(event) => setDelivery({ ...delivery, locationId: event.target.value })}
            className="h-9 w-full rounded-lg bg-white px-2 text-sm ring-1 ring-ink-200 disabled:bg-ink-50"
          >
            <option value="">{t('purchasing.choose_location')}</option>
            {shelves.map((location) => (
              <option key={location.id} value={location.id}>
                {location.location_code} · {location.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('purchasing.delivery_note')}>
          <Input
            dir="auto"
            maxLength={120}
            value={delivery.documentReference}
            onChange={(event) =>
              setDelivery({ ...delivery, documentReference: event.target.value })
            }
          />
        </Field>
        <Field label={t('purchasing.received_date')}>
          <Input
            type="date"
            max={today()}
            value={delivery.receivedDate}
            onChange={(event) => setDelivery({ ...delivery, receivedDate: event.target.value })}
          />
        </Field>
      </div>
      <ul className="divide-y divide-ink-100 border-t border-ink-100">
        {delivery.lines.map((line) => {
          const ordered = byId.get(line.lineId);
          if (!ordered) return null;
          return (
            <li key={line.lineId} className="space-y-2 px-4 py-3">
              <p className="text-sm text-ink-900">
                <span dir="auto">{ordered.product_name}</span>{' '}
                <span className="text-xs text-ink-500">
                  {t('purchasing.still_owed', { units: qty(ordered.remaining_quantity) })}
                </span>
              </p>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <Field label={t('purchasing.arrived')}>
                  <Input
                    inputMode="numeric"
                    value={line.quantity}
                    onChange={(event) => setLine(line.lineId, { quantity: event.target.value })}
                  />
                </Field>
                <Field label={t('purchasing.batch_number')}>
                  <Input
                    dir="ltr"
                    maxLength={120}
                    value={line.batchNumber}
                    onChange={(event) => setLine(line.lineId, { batchNumber: event.target.value })}
                  />
                </Field>
                <Field label={t('purchasing.expiry_date')}>
                  <Input
                    type="date"
                    value={line.expiryDate}
                    onChange={(event) => setLine(line.lineId, { expiryDate: event.target.value })}
                  />
                </Field>
                <Field label={t('purchasing.manufacture_date')}>
                  <Input
                    type="date"
                    value={line.manufactureDate}
                    onChange={(event) =>
                      setLine(line.lineId, { manufactureDate: event.target.value })
                    }
                  />
                </Field>
              </div>
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 px-4 py-3">
        <p className="text-xs text-ink-500">
          {problem ? t(`purchasing.arrival_${problem}`) : t('purchasing.quarantine_note')}
        </p>
        <Button
          type="button"
          loading={receive.isPending}
          disabled={problem !== null}
          onClick={() => {
            setFailure(null);
            receive.mutate();
          }}
        >
          {t('purchasing.receive_save')}
        </Button>
      </div>
      {failure ? <Notice tone="bad">{failure}</Notice> : null}
    </div>
  );
}

/* ---------------------------------------------------------- one order */

function OrderPanel({
  orderId,
  onEdit,
  onBack,
  onGone,
}: {
  orderId: string;
  onEdit: (order: ApiPurchaseOrder) => void;
  onBack: () => void;
  onGone: () => void;
}) {
  const { t } = useTranslation();
  const session = useSession();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<{ tone: 'ok' | 'bad'; text: string } | null>(null);
  const [receiving, setReceiving] = useState(false);
  const query = useQuery({
    queryKey: ['purchase-order', orderId],
    queryFn: () => api.getAt<ApiPurchaseOrder>(`/api/v1/purchase-orders/${orderId}`),
  });

  const act = useMutation({
    mutationFn: async (step: 'submit' | 'approve' | 'cancel' | 'delete') => {
      if (step === 'delete') {
        await api.remove(`/api/v1/purchase-orders/${orderId}`);
        return null;
      }
      return api.post<ApiPurchaseOrder>(`/api/v1/purchase-orders/${orderId}/${step}`, {});
    },
    onSuccess: async (order, step) => {
      await queryClient.invalidateQueries({ queryKey: ORDERS_KEY });
      if (!order) {
        onGone();
        return;
      }
      queryClient.setQueryData(['purchase-order', orderId], order);
      setNotice({ tone: 'ok', text: t(`purchasing.done_${step}`, { number: order.po_number }) });
    },
    onError: (error) => setNotice({ tone: 'bad', text: purchasingErrorMessage(error, t) }),
  });

  if (query.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (query.isError || !query.data) {
    return (
      <ErrorState
        title={t('purchasing.error_load')}
        onRetry={() => query.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  const order = query.data;
  const steps = nextSteps(order, {
    me: session?.id ?? '',
    manage: can(session, 'purchasing.manage'),
    approve: can(session, 'purchasing.approve'),
    remove: can(session, 'purchasing.delete'),
  });

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline lg:hidden"
      >
        <ChevronLeft className="flip-rtl size-3.5" aria-hidden />
        {t('purchasing.back_to_list')}
      </button>
      <Card>
        <CardHeader
          title={
            <span>
              <bdi>{order.po_number}</bdi> · <span dir="auto">{order.supplier_name}</span>
            </span>
          }
          hint={
            order.expected_delivery_date
              ? t('purchasing.expected_on', { date: isoDate(order.expected_delivery_date) })
              : undefined
          }
          action={
            <Badge tone={STATUS_TONE[order.status]}>{t(`purchasing.status_${order.status}`)}</Badge>
          }
        />
        {notice ? <Notice tone={notice.tone}>{notice.text}</Notice> : null}
        {waitsOnSomeoneElse(order, session?.id ?? '') ? (
          <p className="mx-4 mt-3 rounded-lg bg-warn-100 px-3 py-2 text-xs text-warn-700">
            {t('purchasing.someone_else_approves')}
          </p>
        ) : null}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-ink-500">
              <tr>
                <th className="px-4 py-2 text-start font-medium">{t('purchasing.product')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('purchasing.ordered')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('purchasing.received')}</th>
                <th className="px-2 py-2 text-end font-medium">{t('purchasing.unit_cost_ht')}</th>
                <th className="px-4 py-2 text-end font-medium">{t('purchasing.line_total')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {order.lines.map((line) => (
                <tr key={line.id}>
                  <td className="px-4 py-2">
                    <span dir="auto" className="block text-ink-900">
                      {line.product_name}
                    </span>
                    <bdi className="text-xs text-ink-500">{line.product_code}</bdi>
                  </td>
                  <td className="px-2 py-2 text-end tabular-nums">{qty(line.ordered_quantity)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{qty(line.received_quantity)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">
                    <bdi>{money(line.unit_cost, order.currency_code)}</bdi>
                  </td>
                  <td className="px-4 py-2 text-end tabular-nums">
                    <bdi>{money(line.line_subtotal, order.currency_code)}</bdi>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 px-4 py-3">
          <p className="text-sm">
            <span className="text-ink-500">{t('purchasing.total_ht')} </span>
            <span className="font-semibold tabular-nums text-ink-900">
              <bdi>{money(order.subtotal, order.currency_code)}</bdi>
            </span>
          </p>
          <div className="flex flex-wrap gap-2">
            {steps.includes('delete') ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={act.isPending}
                onClick={() => act.mutate('delete')}
              >
                {t('purchasing.delete')}
              </Button>
            ) : null}
            {steps.includes('cancel') ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={act.isPending}
                onClick={() => act.mutate('cancel')}
              >
                {t('purchasing.cancel_order')}
              </Button>
            ) : null}
            {steps.includes('edit') ? (
              <Button type="button" variant="secondary" size="sm" onClick={() => onEdit(order)}>
                {t('purchasing.edit')}
              </Button>
            ) : null}
            {steps.includes('submit') ? (
              <Button
                type="button"
                size="sm"
                loading={act.isPending && act.variables === 'submit'}
                onClick={() => act.mutate('submit')}
              >
                {t('purchasing.send_for_approval')}
              </Button>
            ) : null}
            {steps.includes('approve') ? (
              <Button
                type="button"
                variant="success"
                size="sm"
                loading={act.isPending && act.variables === 'approve'}
                onClick={() => act.mutate('approve')}
              >
                {t('purchasing.approve')}
              </Button>
            ) : null}
            {steps.includes('receive') && !receiving ? (
              <Button type="button" size="sm" onClick={() => setReceiving(true)}>
                {t('purchasing.receive')}
              </Button>
            ) : null}
          </div>
        </div>
        <p className="px-4 pb-3 text-[0.6875rem] text-ink-500">{t('purchasing.no_tax_note')}</p>
        {receiving && steps.includes('receive') ? (
          <ReceiveForm
            key={order.id}
            order={order}
            onReceived={(number) => {
              setReceiving(false);
              setNotice({ tone: 'ok', text: t('purchasing.done_receive', { number }) });
            }}
          />
        ) : null}
      </Card>
      {order.receipts.length > 0 ? (
        <Card>
          <CardHeader title={t('purchasing.deliveries')} />
          <ul className="divide-y divide-ink-100">
            {order.receipts.map((receipt) => (
              <li key={receipt.id} className="flex justify-between gap-3 px-4 py-2 text-sm">
                <bdi className="text-ink-900">{receipt.receipt_number}</bdi>
                <span className="text-xs text-ink-500">
                  {isoDate(receipt.received_date)}
                  {receipt.supplier_document_reference ? (
                    <>
                      {' · '}
                      <bdi>{receipt.supplier_document_reference}</bdi>
                    </>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}

/* --------------------------------------------------------------- page */

type View =
  | { kind: 'none' }
  | { kind: 'order'; id: string }
  | { kind: 'form'; order: ApiPurchaseOrder | null };

export function PurchaseOrdersPage() {
  const { t } = useTranslation();
  const session = useSession();
  const [stage, setStage] = useState<Stage>('to_receive');
  const [view, setView] = useState<View>({ kind: 'none' });
  const orders = useQuery({
    queryKey: ORDERS_KEY,
    queryFn: () =>
      api.getAt<Page<ApiPurchaseOrder>>('/api/v1/purchase-orders', { page: 1, page_size: 100 }),
  });
  const open = view.kind !== 'none';

  return (
    <div className="space-y-4">
      {can(session, 'purchasing.manage') ? (
        <div className="flex justify-end">
          <Button type="button" onClick={() => setView({ kind: 'form', order: null })}>
            <Plus className="size-4" aria-hidden />
            {t('purchasing.new_order')}
          </Button>
        </div>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
        <div className={cn(open && 'hidden lg:block')}>
          {orders.isPending ? (
            <Card>
              <LoadingBlock label={t('common.loading')} />
            </Card>
          ) : orders.isError ? (
            <Card>
              <ErrorState
                title={t('purchasing.error_load')}
                onRetry={() => orders.refetch()}
                retryLabel={t('common.retry')}
              />
            </Card>
          ) : (
            <OrderList
              orders={orders.data.items}
              stage={stage}
              onStage={setStage}
              selectedId={view.kind === 'order' ? view.id : null}
              onSelect={(id) => setView({ kind: 'order', id })}
            />
          )}
        </div>
        {view.kind === 'order' ? (
          <OrderPanel
            key={view.id}
            orderId={view.id}
            onEdit={(order) => setView({ kind: 'form', order })}
            onBack={() => setView({ kind: 'none' })}
            onGone={() => setView({ kind: 'none' })}
          />
        ) : view.kind === 'form' ? (
          <OrderForm
            key={view.order?.id ?? 'new'}
            order={view.order}
            onSaved={(order) => {
              setStage(stageOf(order.status));
              setView({ kind: 'order', id: order.id });
            }}
            onBack={() =>
              setView(view.order ? { kind: 'order', id: view.order.id } : { kind: 'none' })
            }
          />
        ) : null}
      </div>
    </div>
  );
}
