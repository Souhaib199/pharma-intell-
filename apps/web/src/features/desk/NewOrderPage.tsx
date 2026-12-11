import { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, ShieldAlert, Trash2, TriangleAlert } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';

import { cn } from '../../lib/cn';
import { money, qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button, Card, CardHeader, Field, Input } from '../../components/ui/primitives';
import { type ComboOption, Combobox } from '../../components/ui/Combobox';
import { adminErrorMessage } from '../admin/admin-data';
import type { ApiPharmacy } from '../parties/party-data';
import type { ApiProductPricing } from '../pricing/price-list-data';
import {
  type ApiCreditPosition,
  type EntryLine,
  addLine,
  creditView,
  lineTotal,
  orderBody,
  orderTotal,
  parseQuantity,
} from './order-entry-data';

/**
 * A new order taken by the desk: the pharmacy, the products at today's
 * price, the stock that can actually be sold, and where the pharmacy stands
 * on credit. Placing it creates, submits and confirms it in one go, and the
 * order desk carries on from there.
 */

function CreditPanel({ pharmacyId, total }: { pharmacyId: string; total: string }) {
  const { t } = useTranslation();
  const position = useQuery({
    queryKey: ['order-credit', pharmacyId],
    queryFn: () =>
      api.getAt<ApiCreditPosition>('/api/v1/orders/credit', { pharmacy_id: pharmacyId }),
  });
  if (!position.data) return null;
  const view = creditView(position.data, total);
  return (
    <div className="space-y-2">
      <dl className="grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-ink-500">{t('desk.credit_owed')}</dt>
          <dd className="tabular-nums text-ink-900">
            <bdi>{money(view.owed)}</bdi>
          </dd>
        </div>
        <div>
          <dt className="text-ink-500">{t('desk.credit_after')}</dt>
          <dd className="tabular-nums text-ink-900">
            <bdi>{money(view.after)}</bdi>
          </dd>
        </div>
        <div>
          <dt className="text-ink-500">{t('desk.credit_limit')}</dt>
          <dd className="tabular-nums text-ink-900">
            {view.limit === null ? t('desk.credit_no_limit') : <bdi>{money(view.limit)}</bdi>}
          </dd>
        </div>
      </dl>
      {view.onHold ? (
        <p
          role="alert"
          className="flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-xs text-danger-700"
        >
          <ShieldAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          {t('desk.credit_on_hold')}
        </p>
      ) : view.overBy ? (
        <p
          role="status"
          className="flex items-start gap-2 rounded-lg bg-warn-100 px-3 py-2 text-xs text-warn-700"
        >
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          {t('desk.credit_over', { amount: money(view.overBy) })}
        </p>
      ) : null}
    </div>
  );
}

function LineRow({
  line,
  locked,
  onQuantity,
  onRemove,
}: {
  line: EntryLine;
  locked: boolean;
  onQuantity: (quantity: number) => void;
  onRemove: () => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState(String(line.quantity));
  const stock = useQuery({
    queryKey: ['order-availability', line.productId],
    queryFn: () =>
      api.getAt<{ released_usable: number }>('/api/v1/orders/availability', {
        product_id: line.productId,
      }),
  });
  const released = stock.data?.released_usable ?? null;
  const short = released !== null && line.quantity > released;
  return (
    <li className="px-4 py-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p dir="auto" className="truncate text-sm font-medium text-ink-900">
            {line.name}
          </p>
          <p className="code text-[0.6875rem] text-ink-400">
            <bdi>{line.code}</bdi> · <bdi>{money(line.price)}</bdi>
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          disabled={locked}
          aria-label={t('desk.remove_line', { name: line.name })}
          onClick={onRemove}
        >
          <Trash2 className="size-3.5" aria-hidden />
        </Button>
      </div>
      <div className="mt-2 flex flex-wrap items-end gap-3">
        <label className="block w-28">
          <span className="mb-1 block text-[0.6875rem] text-ink-500">{t('desk.quantity')}</span>
          <Input
            dir="ltr"
            inputMode="numeric"
            className="tabular-nums"
            aria-label={t('desk.quantity_of', { name: line.name })}
            disabled={locked}
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              const parsed = parseQuantity(event.target.value);
              if (parsed !== null) onQuantity(parsed);
            }}
          />
        </label>
        <p className="text-xs">
          <span className="block text-ink-500">{t('desk.released_stock')}</span>
          <span className={cn('tabular-nums', short ? 'font-semibold text-sev-critical' : '')}>
            <bdi>{released === null ? '—' : qty(released)}</bdi>
          </span>
        </p>
        <p className="ms-auto text-end text-xs">
          <span className="block text-ink-500">{t('desk.col_total')}</span>
          <span className="tabular-nums text-ink-900">
            <bdi>{money(lineTotal(line))}</bdi>
          </span>
        </p>
      </div>
      {parseQuantity(text) === null ? (
        <p role="alert" className="mt-1 text-xs text-danger-700">
          {t('desk.quantity_wrong')}
        </p>
      ) : short ? (
        <p className="mt-1 text-xs text-sev-critical">
          {t('desk.short_line', { count: released ?? 0 })}
        </p>
      ) : null}
    </li>
  );
}

export function NewOrderPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [pharmacy, setPharmacy] = useState<ComboOption | null>(null);
  const [lines, setLines] = useState<EntryLine[]>([]);
  const [reference, setReference] = useState('');
  const [unpriced, setUnpriced] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const found = useRef(new Map<string, ApiProductPricing>());
  // Once the order exists on the server, a second try carries on from where
  // the first stopped instead of creating a duplicate.
  const [saved, setSaved] = useState<{ id: string; number: string; status: string } | null>(null);
  const locked = saved !== null;
  const total = orderTotal(lines);

  const searchPharmacies = useCallback(async (query: string): Promise<ComboOption[]> => {
    const page = await api.getAt<{ items: ApiPharmacy[] }>('/api/v1/pharmacies', {
      search: query.trim() || undefined,
      status: 'active',
      page_size: 20,
    });
    return page.items.map((item) => ({
      value: item.id,
      label: item.trade_name ?? item.legal_name,
      hint: item.customer_code,
    }));
  }, []);

  const searchProducts = useCallback(
    async (query: string): Promise<ComboOption[]> => {
      const page = await api.getAt<{ items: ApiProductPricing[] }>('/api/v1/pricing/products', {
        search: query.trim() || undefined,
        page_size: 20,
      });
      return page.items.map((item) => {
        found.current.set(item.product_id, item);
        return {
          value: item.product_id,
          label: item.product_name,
          hint: `${item.product_code} · ${
            item.price ? money(item.price.unit_price, item.currency_code) : t('pricing.no_price')
          }`,
        };
      });
    },
    [t],
  );

  const place = useMutation({
    mutationFn: async () => {
      let order = saved;
      if (order === null) {
        const created = await api.post<{ id: string; order_number: string; status: string }>(
          '/api/v1/orders',
          orderBody(pharmacy!.value, lines, reference),
        );
        order = { id: created.id, number: created.order_number, status: created.status };
        setSaved(order);
      }
      if (order.status === 'draft') {
        await api.post(`/api/v1/orders/${order.id}/submit`);
        order = { ...order, status: 'submitted' };
        setSaved(order);
      }
      if (order.status === 'submitted') {
        await api.post(`/api/v1/orders/${order.id}/confirm`);
      }
      return order.id;
    },
    onSuccess: async (orderId) => {
      await queryClient.invalidateQueries({ queryKey: ['desk'] });
      navigate(`/orders?order=${orderId}`);
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  const ready = pharmacy !== null && lines.length > 0 && lines.every((line) => line.quantity > 0);

  return (
    <div className="space-y-4">
      <Link
        to="/orders"
        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
      >
        <ChevronLeft className="flip-rtl size-3.5" aria-hidden />
        {t('desk.back_to_desk')}
      </Link>

      <Card>
        <CardHeader title={t('desk.new_order')} hint={t('desk.new_order_hint')} />
        <div className="space-y-4 p-4">
          <Field label={t('desk.pharmacy')} required>
            <Combobox
              value={pharmacy}
              onChange={(option) => {
                setPharmacy(option);
                setFailure(null);
              }}
              disabled={locked}
              onSearch={searchPharmacies}
              placeholder={t('desk.pharmacy_search')}
              emptyLabel={t('parties.none_match')}
            />
          </Field>
          {pharmacy ? <CreditPanel pharmacyId={pharmacy.value} total={total} /> : null}
          <Field label={t('desk.reference')}>
            <Input
              dir="auto"
              maxLength={120}
              disabled={locked}
              value={reference}
              onChange={(event) => setReference(event.target.value)}
            />
          </Field>
        </div>
      </Card>

      <Card>
        <CardHeader title={t('desk.products')} />
        <div className="space-y-2 border-b border-ink-100 p-4">
          <Combobox
            value={null}
            clearable={false}
            disabled={locked}
            onChange={(option) => {
              const row = option ? found.current.get(option.value) : undefined;
              if (!row) return;
              if (!row.price) {
                setUnpriced(row.product_name);
                return;
              }
              setUnpriced(null);
              setLines((current) =>
                addLine(current, {
                  productId: row.product_id,
                  code: row.product_code,
                  name: row.product_name,
                  price: row.price!.unit_price,
                  quantity: 1,
                }),
              );
            }}
            onSearch={searchProducts}
            placeholder={t('desk.product_search')}
            emptyLabel={t('parties.none_match')}
          />
          {unpriced ? (
            <p role="alert" dir="auto" className="text-xs text-warn-700">
              {t('desk.product_unpriced', { name: unpriced })}
            </p>
          ) : null}
        </div>
        {lines.length === 0 ? (
          <p className="px-4 py-8 text-center text-xs text-ink-400">{t('desk.no_lines')}</p>
        ) : (
          <ul className="divide-y divide-ink-100">
            {lines.map((line) => (
              <LineRow
                key={line.productId}
                line={line}
                locked={locked}
                onQuantity={(quantity) =>
                  setLines((current) =>
                    current.map((item) =>
                      item.productId === line.productId ? { ...item, quantity } : item,
                    ),
                  )
                }
                onRemove={() =>
                  setLines((current) => current.filter((item) => item.productId !== line.productId))
                }
              />
            ))}
          </ul>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-100 px-4 py-3">
          <p className="text-sm">
            <span className="text-ink-500">{t('desk.order_total')} </span>
            <span className="font-semibold tabular-nums text-ink-900">
              <bdi>{money(total)}</bdi>
            </span>
          </p>
          <Button
            type="button"
            loading={place.isPending}
            disabled={!ready}
            onClick={() => {
              setFailure(null);
              place.mutate();
            }}
          >
            {t(locked ? 'desk.place_again' : 'desk.place_order')}
          </Button>
        </div>
        <p className="px-4 pb-3 text-[0.6875rem] text-ink-500">{t('desk.no_tax_note')}</p>
        {failure ? (
          <p
            role="alert"
            dir="auto"
            className="mx-4 mb-4 rounded-lg bg-danger-100 px-3 py-2 text-xs text-danger-700"
          >
            {failure}
            {saved ? (
              <span className="mt-1 block">{t('desk.saved_as', { number: saved.number })}</span>
            ) : null}
          </p>
        ) : null}
      </Card>
    </div>
  );
}
