import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import {
  Loader2,
  Minus,
  Plus,
  ScanLine,
  Search,
  ShoppingCart,
  SlidersHorizontal,
  X,
} from 'lucide-react';

import { cn } from '../../lib/cn';
import { money } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Badge } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import { BasketSheet } from './BasketSheet';
import { CatalogueFilterPanel, ColdChainMark } from './CatalogueFilterPanel';
import {
  type ApiCataloguePage,
  type CatalogueFilters,
  type CatalogueItem,
  NO_FILTERS,
  canOrder,
  countActive,
  stockBand,
  toFacets,
  toItem,
  toQuery,
} from './catalogue-filters';

/**
 * The catalogue a pharmacy orders from.
 *
 * The quantity beside each line is the depot's gated availability —
 * received, released, and put away somewhere that suits it. A line that
 * has not cleared all three reads zero and cannot be added, because the
 * alternative is a pharmacy ordering stock nobody can pick.
 *
 * Searching and filtering happen on the server. Filtering a fetched page
 * would make "12 results" mean "12 of the 25 I happen to hold", which is
 * a different and much less useful statement.
 */

const PAGE_SIZE = 50;

function StockDot({ item }: { item: CatalogueItem }) {
  const { t } = useTranslation();
  const band = stockBand(item);
  const tone = band === 'in' ? 'bg-accent-500' : band === 'low' ? 'bg-warn-500' : 'bg-ink-300';
  return (
    <span className="flex items-center gap-1.5 text-[0.6875rem] text-ink-500">
      <span className={cn('size-1.5 rounded-full', tone)} aria-hidden />
      {band === 'out' ? (
        t('portal.out_of_stock')
      ) : (
        <bdi className="tabular-nums">{t('portal.units_available', { count: item.available })}</bdi>
      )}
    </span>
  );
}

/** A tile of initials. No product photography exists, and none is invented. */
function PackShot({ item }: { item: CatalogueItem }) {
  const initials = item.name.slice(0, 2).toUpperCase();
  return (
    <div
      className={cn(
        'grid size-14 shrink-0 place-items-center rounded-xl text-sm font-bold',
        item.coldChain ? 'bg-brand-50 text-brand-700' : 'bg-ink-100 text-ink-500',
      )}
      aria-hidden
    >
      <bdi>{initials}</bdi>
    </div>
  );
}

function Stepper({
  value,
  max,
  onChange,
}: {
  value: number;
  max: number;
  onChange: (next: number) => void;
}) {
  const { t } = useTranslation();
  if (value === 0) {
    return (
      <button
        type="button"
        onClick={() => onChange(1)}
        className="grid size-9 place-items-center rounded-xl bg-brand-600 text-white"
        aria-label={t('portal.add')}
      >
        <Plus className="size-4" aria-hidden />
      </button>
    );
  }
  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => onChange(value - 1)}
        className="grid size-8 place-items-center rounded-lg bg-ink-100 text-ink-700"
        aria-label={t('portal.remove_one')}
      >
        <Minus className="size-3.5" aria-hidden />
      </button>
      <span className="w-6 text-center text-sm font-semibold tabular-nums">
        <bdi>{value}</bdi>
      </span>
      <button
        type="button"
        disabled={value >= max}
        onClick={() => onChange(value + 1)}
        className="grid size-8 place-items-center rounded-lg bg-brand-600 text-white disabled:bg-ink-200 disabled:text-ink-400"
        aria-label={t('portal.add_one')}
      >
        <Plus className="size-3.5" aria-hidden />
      </button>
    </div>
  );
}

export function PortalCatalogue() {
  const { t } = useTranslation();
  const [cart, setCart] = useState<Record<string, number>>({});
  const [filters, setFilters] = useState<CatalogueFilters>(NO_FILTERS);
  const [typed, setTyped] = useState('');
  const [search, setSearch] = useState('');
  const [panelOpen, setPanelOpen] = useState(false);
  const [basketOpen, setBasketOpen] = useState(false);

  // A request per keystroke would hammer the depot's server from every
  // pharmacy at once; a pause of a few hundred milliseconds is invisible
  // to the person typing.
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed), 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const query = useQuery({
    queryKey: ['portal', 'catalog', filters, search],
    queryFn: () =>
      api.get('/api/v1/portal/catalog', {
        page: 1,
        page_size: PAGE_SIZE,
        ...toQuery(filters, search),
      }),
  });

  const page = query.data as ApiCataloguePage | undefined;
  const items = useMemo(() => (page?.items ?? []).map(toItem), [page]);
  const facets = useMemo(() => toFacets(page?.facets ?? null), [page]);
  const active = countActive(filters);

  // The basket holds what was added, with the line it was added from, so
  // it survives a filter change that drops the product out of view.
  const [basket, setBasket] = useState<Record<string, CatalogueItem>>({});
  const lines = Object.entries(cart)
    .filter(([, n]) => n > 0)
    .map(([id, n]) => ({ item: basket[id], quantity: n }))
    .filter((line): line is { item: CatalogueItem; quantity: number } => Boolean(line.item));
  const cartCount = lines.reduce((sum, line) => sum + line.quantity, 0);
  const cartTotal = lines.reduce((sum, line) => sum + (line.item.price ?? 0) * line.quantity, 0);

  return (
    <div className="flex min-h-full flex-col bg-ink-50 pb-28">
      <div className="bg-white px-5 pt-5 pb-3">
        <div className="flex items-center gap-2">
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl bg-ink-100 px-3 py-2.5">
            <Search className="size-4 shrink-0 text-ink-400" aria-hidden />
            <input
              value={typed}
              onChange={(event) => setTyped(event.target.value)}
              placeholder={t('portal.search_placeholder')}
              aria-label={t('portal.search_placeholder')}
              className="min-w-0 flex-1 bg-transparent text-sm text-ink-900 placeholder:text-ink-400 focus:outline-none"
            />
            {typed ? (
              <button
                type="button"
                onClick={() => setTyped('')}
                aria-label={t('common.cancel')}
                className="shrink-0 text-ink-400"
              >
                <X className="size-4" aria-hidden />
              </button>
            ) : (
              <ScanLine className="size-4 shrink-0 text-brand-600" aria-hidden />
            )}
          </div>
          <button
            type="button"
            onClick={() => setPanelOpen(true)}
            aria-label={t('filter.title')}
            className="relative grid size-11 shrink-0 place-items-center rounded-xl bg-brand-600 text-white"
          >
            <SlidersHorizontal className="size-4" aria-hidden />
            {active > 0 ? (
              <span className="absolute -top-1 -end-1 grid size-5 place-items-center rounded-full bg-accent-500 text-[0.625rem] font-bold text-white">
                <bdi>{active}</bdi>
              </span>
            ) : null}
          </button>
        </div>

        <p className="mt-3 text-xs text-ink-500">
          {query.isPending ? (
            <span className="flex items-center gap-1.5">
              <Loader2 className="size-3 animate-spin" aria-hidden />
              {t('common.loading')}
            </span>
          ) : (
            t('portal.products_count', { count: page?.total ?? 0 })
          )}
        </p>
      </div>

      {query.error ? (
        <div className="flex flex-1 flex-col items-center justify-center px-8 py-16 text-center">
          <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
          <p dir="auto" className="mt-1 text-xs text-ink-500">
            {signInErrorMessage(query.error, t)}
          </p>
        </div>
      ) : items.length === 0 && !query.isPending ? (
        <div className="flex flex-1 flex-col items-center justify-center px-8 py-16 text-center">
          <Search className="size-7 text-ink-300" aria-hidden />
          <p className="mt-3 text-sm font-medium text-ink-700">{t('filter.no_results')}</p>
          <button
            type="button"
            onClick={() => {
              setFilters(NO_FILTERS);
              setTyped('');
            }}
            className="mt-4 rounded-xl bg-ink-100 px-4 py-2 text-xs font-medium text-ink-700"
          >
            {t('filter.clear')}
          </button>
        </div>
      ) : (
        <ul className="flex-1 space-y-2 px-5 pt-3">
          {items.map((item) => {
            const orderable = canOrder(item);
            return (
              <li
                key={item.id}
                className={cn(
                  'flex items-center gap-3 rounded-2xl bg-white p-3 shadow-(--shadow-card)',
                  !orderable && 'opacity-70',
                )}
              >
                <PackShot item={item} />
                <div className="min-w-0 flex-1">
                  <p dir="auto" className="truncate text-sm font-semibold text-ink-900">
                    {item.name}
                  </p>
                  {item.strength || item.presentation ? (
                    <p dir="auto" className="truncate text-xs text-ink-600">
                      {[item.strength, item.presentation].filter(Boolean).join(' · ')}
                    </p>
                  ) : null}
                  <p dir="auto" className="truncate text-xs text-ink-400">
                    {item.maker ?? '—'}
                  </p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2">
                    <StockDot item={item} />
                    {item.coldChain ? (
                      <Badge tone="brand">
                        <ColdChainMark />
                        {t('filter.cold_chain')}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-1 text-base font-bold text-ink-900">
                    <bdi>{item.price === null ? t('portal.no_price') : money(item.price)}</bdi>
                  </p>
                </div>
                {orderable ? (
                  <Stepper
                    value={cart[item.id] ?? 0}
                    max={item.available}
                    onChange={(next) => {
                      setCart((current) => ({ ...current, [item.id]: next }));
                      setBasket((current) => ({ ...current, [item.id]: item }));
                    }}
                  />
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {cartCount > 0 ? (
        <div className="fixed inset-x-0 bottom-20 z-30 px-5">
          <button
            type="button"
            onClick={() => setBasketOpen(true)}
            className="flex w-full items-center gap-3 rounded-2xl bg-navy-950 px-4 py-3 text-white shadow-(--shadow-raise)"
          >
            <ShoppingCart className="size-4 shrink-0" aria-hidden />
            <span className="text-sm font-medium">
              <bdi>{t('portal.cart_lines', { count: cartCount })}</bdi>
            </span>
            <span className="ms-auto text-sm font-bold tabular-nums">
              <bdi>{money(cartTotal)}</bdi>
            </span>
          </button>
        </div>
      ) : null}

      <BasketSheet
        open={basketOpen}
        lines={lines}
        onQuantity={(productId, quantity) =>
          setCart((current) => ({ ...current, [productId]: Math.max(0, quantity) }))
        }
        onClose={() => setBasketOpen(false)}
        onPlaced={() => {
          setCart({});
          setBasket({});
        }}
      />

      <CatalogueFilterPanel
        open={panelOpen}
        filters={filters}
        facets={facets}
        resultCount={page?.total ?? 0}
        onChange={setFilters}
        onClose={() => setPanelOpen(false)}
      />
    </div>
  );
}
