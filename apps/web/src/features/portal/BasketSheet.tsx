import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, Loader2, Minus, Plus, TriangleAlert, X } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import type { CatalogueItem } from './catalogue-filters';

/**
 * The basket, and the order it becomes.
 *
 * Placing an order carries an idempotency key generated once when the
 * sheet opens, not per attempt. A pharmacy on a poor connection taps the
 * button twice and gets one order; the server returns the same one rather
 * than making a second.
 *
 * Quantities are capped at what the depot can actually pick. The server
 * refuses an over-order anyway, but finding out at the end of a checkout
 * is a worse way to learn it than not being able to type the number.
 */

export type BasketLine = { item: CatalogueItem; quantity: number };

function newKey(): string {
  return `order-${crypto.randomUUID()}`;
}

function Placed({ orderNumber, onDone }: { orderNumber: string; onDone: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-8 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-accent-50" aria-hidden>
        <Check className="size-7 text-accent-600" />
      </span>
      <h2 className="mt-4 text-base font-semibold text-ink-900">{t('portal.order_placed')}</h2>
      <p className="code mt-1 text-sm text-ink-500">
        <bdi>{orderNumber}</bdi>
      </p>
      <p className="mt-3 max-w-xs text-xs leading-relaxed text-ink-500">
        {t('portal.order_placed_hint')}
      </p>
      <Button variant="primary" size="md" className="mt-6 w-full" onClick={onDone}>
        {t('common.confirm')}
      </Button>
    </div>
  );
}

export function BasketSheet({
  open,
  lines,
  onQuantity,
  onClose,
  onPlaced,
}: {
  open: boolean;
  lines: BasketLine[];
  onQuantity: (productId: string, quantity: number) => void;
  onClose: () => void;
  /** Called once the order exists, so the catalogue can empty the basket. */
  onPlaced: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [reference, setReference] = useState('');
  const [failure, setFailure] = useState<string | null>(null);
  const [placed, setPlaced] = useState<string | null>(null);
  // One key for this basket, reused across retries.
  const [key, setKey] = useState(newKey);

  const total = lines.reduce((sum, line) => sum + (line.item.price ?? 0) * line.quantity, 0);

  const place = useMutation({
    mutationFn: () =>
      api.post<{ order_number?: string }>(
        '/api/v1/portal/orders',
        {
          items: lines.map((line) => ({ product_id: line.item.id, quantity: line.quantity })),
          customer_reference: reference.trim() || null,
        },
        key,
      ),
    onSuccess: async (order) => {
      setFailure(null);
      setPlaced(order?.order_number ?? '—');
      await queryClient.invalidateQueries({ queryKey: ['portal'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  if (!open) return null;

  function finish() {
    setPlaced(null);
    setReference('');
    setKey(newKey());
    onPlaced();
    onClose();
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col justify-end">
      <button
        type="button"
        aria-label={t('common.close')}
        onClick={placed ? finish : onClose}
        className="flex-1 bg-navy-950/45"
      />
      <section className="flex max-h-[85vh] flex-col rounded-t-3xl bg-white shadow-(--shadow-raise)">
        <header className="flex items-center justify-between border-b border-ink-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-ink-900">{t('portal.basket')}</h2>
          <button
            type="button"
            onClick={placed ? finish : onClose}
            aria-label={t('common.close')}
            className="grid size-8 place-items-center rounded-lg text-ink-400 hover:bg-ink-50"
          >
            <X className="size-4" aria-hidden />
          </button>
        </header>

        {placed ? (
          <div className="flex min-h-72 flex-col py-8">
            <Placed orderNumber={placed} onDone={finish} />
          </div>
        ) : (
          <>
            <ul className="min-h-0 flex-1 divide-y divide-ink-100 overflow-y-auto">
              {lines.map(({ item, quantity }) => (
                <li key={item.id} className="flex items-center gap-3 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <p dir="auto" className="truncate text-sm font-medium text-ink-900">
                      {item.name}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-500">
                      <bdi>{item.price === null ? t('portal.no_price') : money(item.price)}</bdi>
                    </p>
                    {quantity >= item.available ? (
                      <p className="mt-0.5 text-[0.6875rem] text-warn-700">
                        <bdi>{t('portal.all_available', { count: item.available })}</bdi>
                      </p>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => onQuantity(item.id, quantity - 1)}
                      aria-label={t('portal.remove_one')}
                      className="grid size-8 place-items-center rounded-lg bg-ink-100 text-ink-700"
                    >
                      <Minus className="size-3.5" aria-hidden />
                    </button>
                    <span className="w-6 text-center text-sm font-semibold tabular-nums">
                      <bdi>{quantity}</bdi>
                    </span>
                    <button
                      type="button"
                      disabled={quantity >= item.available}
                      onClick={() => onQuantity(item.id, quantity + 1)}
                      aria-label={t('portal.add_one')}
                      className="grid size-8 place-items-center rounded-lg bg-brand-600 text-white disabled:bg-ink-200 disabled:text-ink-400"
                    >
                      <Plus className="size-3.5" aria-hidden />
                    </button>
                  </div>
                  <span className="w-20 shrink-0 text-end text-sm font-semibold tabular-nums">
                    <bdi>{money((item.price ?? 0) * quantity)}</bdi>
                  </span>
                </li>
              ))}
            </ul>

            <div className="border-t border-ink-100 px-5 py-4">
              <label className="block">
                <span className="mb-1 block text-[0.6875rem] text-ink-500">
                  {t('portal.your_reference')}
                </span>
                <input
                  value={reference}
                  onChange={(event) => setReference(event.target.value)}
                  dir="auto"
                  maxLength={120}
                  placeholder={t('portal.your_reference_hint')}
                  className="w-full rounded-xl bg-ink-100 px-3 py-2.5 text-sm text-ink-900 placeholder:text-ink-400 focus:outline-2 focus:outline-brand-600"
                />
              </label>

              {failure ? (
                <p
                  role="alert"
                  dir="auto"
                  className="mt-3 flex items-start gap-2 rounded-xl bg-danger-100 px-3 py-2 text-xs text-danger-700"
                >
                  <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                  {failure}
                </p>
              ) : null}

              <div className="mt-4 flex items-baseline justify-between">
                <span className="text-sm text-ink-600">{t('portal.total')}</span>
                <span className="text-lg font-bold text-ink-900 tabular-nums">
                  <bdi>{money(total)}</bdi>
                </span>
              </div>

              <Button
                variant="primary"
                size="md"
                className={cn('mt-3 w-full justify-center')}
                disabled={lines.length === 0 || place.isPending}
                onClick={() => place.mutate()}
              >
                {place.isPending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
                {t('portal.place_order')}
              </Button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
