import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ArrowRight,
  Bell,
  ChevronRight,
  FileText,
  Headphones,
  Home,
  MoreHorizontal,
  Package,
  Plus,
  ScanLine,
  Search,
  ShoppingCart,
  SlidersHorizontal,
  Snowflake,
  X,
} from 'lucide-react';

import { cn } from '../../lib/cn';
import { PortalOrders } from './PortalOrders';
import { money } from '../../lib/format';
import { Badge } from '../../components/ui/primitives';
import {
  CATALOGUE,
  type CatalogueProduct,
  type Filters,
  applyFilters,
  countActive,
  effectivePrice,
  emptyFilters,
} from './catalogue-data';
import { FilterPanel } from './FilterPanel';

/**
 * Pharmacy portal — interface #5.
 *
 * Same design tokens as the internal screens, comfortable density rather
 * than compact: a pharmacist uses this a few times a day, not for eight
 * hours, so it trades information per screen for legibility.
 *
 * This is a customer surface. A pharmacy user authenticates through the
 * portal system and holds portal capabilities, never distributor
 * permissions, so these screens cannot reach warehouse or finance data.
 */

type Product = CatalogueProduct;

const PRODUCTS = CATALOGUE;

const RECENT = [
  { ref: '2048', products: 12, total: '24500', status: 'delivered' as const },
  { ref: '2049', products: 8, total: '16200', status: 'processing' as const },
];

function PackShot({ product, size = 'md' }: { product: Product; size?: 'sm' | 'md' }) {
  return (
    <div
      className={cn(
        'grid shrink-0 place-items-center rounded-xl ring-1 ring-black/5',
        size === 'md' ? 'size-16' : 'size-11',
      )}
      style={{ background: product.accent }}
      aria-hidden
    >
      <span
        className={cn(
          'px-1 text-center leading-tight font-bold text-navy-900/70',
          size === 'md' ? 'text-[0.5rem]' : 'text-[0.4rem]',
        )}
      >
        {product.name.toUpperCase().slice(0, 11)}
      </span>
    </div>
  );
}

function StockDot({ stock }: { stock: Product['stock'] }) {
  const { t } = useTranslation();
  const map = {
    in: { tone: 'bg-accent-500', label: t('portal.in_stock'), text: 'text-accent-700' },
    low: { tone: 'bg-warn-500', label: t('portal.low_stock'), text: 'text-warn-700' },
    out: { tone: 'bg-ink-300', label: t('portal.out_of_stock'), text: 'text-ink-400' },
  }[stock];
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs font-medium', map.text)}>
      <span className={cn('size-1.5 rounded-full', map.tone)} />
      {map.label}
    </span>
  );
}

/* ------------------------------------------------------------------- home */

function PortalHome() {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col">
      {/* Navy header, carried straight from the brand mockup. */}
      <header className="bg-navy-900 px-5 pt-7 pb-7 text-white">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
              <rect x="2" y="11" width="28" height="10" rx="5" fill="#3b74f6" />
              <path d="M16 11h9a5 5 0 0 1 0 10h-9z" fill="#22c55e" />
            </svg>
            <span className="text-base font-semibold">MedixOS</span>
          </div>
          <button type="button" className="relative" aria-label="notifications">
            <Bell className="size-5" aria-hidden />
            <span className="absolute -top-1 -end-1 grid size-4 place-items-center rounded-full bg-danger-500 text-[0.5rem] font-bold">
              1
            </span>
          </button>
        </div>

        <p className="mt-5 text-sm text-white/70">{t('portal.greeting')},</p>
        <p className="text-lg font-semibold">{t('portal.pharmacy')}</p>

        <div className="mt-4 flex items-center justify-between rounded-2xl bg-linear-to-r from-brand-600 to-accent-500 p-4">
          <div>
            <p className="text-xs text-white/85">{t('portal.outstanding')}</p>
            <p className="mt-1 text-4xl font-bold tabular-nums">08</p>
            <p className="mt-1 text-xs text-white/85">{t('portal.ready', { count: 3 })}</p>
          </div>
          <Package className="size-11 text-white/85" aria-hidden />
        </div>
      </header>

      <div className="-mt-4 flex-1 rounded-t-3xl bg-ink-50 px-5 pt-5 pb-24">
        <h2 className="text-base font-semibold text-ink-900">{t('portal.quick')}</h2>
        <div className="mt-3 grid grid-cols-2 gap-3">
          {[
            { icon: ShoppingCart, label: 'new_order', hint: 'new_order_hint' },
            { icon: Package, label: 'my_orders', hint: 'my_orders_hint' },
            { icon: FileText, label: 'invoices', hint: 'invoices_hint' },
            { icon: Headphones, label: 'support', hint: 'support_hint' },
          ].map((action) => {
            const Icon = action.icon;
            return (
              <button
                key={action.label}
                type="button"
                className="relative flex flex-col items-start gap-2 rounded-2xl bg-white p-4 text-start shadow-(--shadow-card)"
              >
                <Icon className="size-6 text-brand-600" aria-hidden />
                <span className="block text-sm leading-snug font-semibold text-ink-900">
                  {t(`portal.${action.label}`)}
                </span>
                <span className="block pe-5 text-xs leading-snug text-ink-500">
                  {t(`portal.${action.hint}`)}
                </span>
                <ChevronRight
                  className="flip-rtl absolute end-3 bottom-3 size-4 text-ink-300"
                  aria-hidden
                />
              </button>
            );
          })}
        </div>

        <div className="mt-6 flex items-center justify-between">
          <h2 className="text-base font-semibold text-ink-900">{t('portal.recent')}</h2>
          <button type="button" className="text-xs font-medium text-brand-600">
            {t('portal.see_all')}
          </button>
        </div>

        <ul className="mt-3 space-y-2">
          {RECENT.map((order, index) => (
            <li
              key={order.ref}
              className="flex items-center gap-3 rounded-2xl bg-white p-3 shadow-(--shadow-card)"
            >
              <PackShot product={PRODUCTS[index]} size="sm" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-ink-900">
                  <bdi>#{order.ref}</bdi>
                </p>
                <p className="mt-0.5 truncate text-xs text-ink-500">
                  {t('portal.products_count', { count: order.products })} ·{' '}
                  <bdi>{money(order.total)}</bdi>
                </p>
              </div>
              <Badge tone={order.status === 'delivered' ? 'success' : 'brand'}>
                {t(`portal.status_${order.status}`)}
              </Badge>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- catalogue */

function PortalCatalogue() {
  const { t } = useTranslation();
  const [cart, setCart] = useState<Record<string, number>>({ TACHI1G: 1 });
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<'default' | 'price_asc' | 'price_desc' | 'name'>('default');
  const [panelOpen, setPanelOpen] = useState(false);

  const active = countActive(filters);

  const results = useMemo(() => {
    const list = applyFilters(CATALOGUE, filters, query);
    const sorted = [...list];
    if (sort === 'price_asc') sorted.sort((a, b) => effectivePrice(a) - effectivePrice(b));
    if (sort === 'price_desc') sorted.sort((a, b) => effectivePrice(b) - effectivePrice(a));
    if (sort === 'name') sorted.sort((a, b) => a.name.localeCompare(b.name));
    return sorted;
  }, [filters, query, sort]);

  const count = Object.values(cart).reduce((sum, n) => sum + n, 0);
  const total = Object.entries(cart).reduce((sum, [code, n]) => {
    const product = CATALOGUE.find((p) => p.code === code);
    return sum + (product ? effectivePrice(product) * n : 0);
  }, 0);

  // Active filters as removable chips, so one can be dropped without
  // reopening the panel.
  const chips: { key: string; label: string; clear: () => void }[] = [];
  filters.therapeutic.forEach((value) =>
    chips.push({
      key: `th-${value}`,
      label: t(`filter.th_${value}`),
      clear: () => {
        const next = new Set(filters.therapeutic);
        next.delete(value);
        setFilters({ ...filters, therapeutic: next });
      },
    }),
  );
  filters.maker.forEach((value) =>
    chips.push({
      key: `mk-${value}`,
      label: value,
      clear: () => {
        const next = new Set(filters.maker);
        next.delete(value);
        setFilters({ ...filters, maker: next });
      },
    }),
  );
  filters.form.forEach((value) =>
    chips.push({
      key: `fm-${value}`,
      label: t(`filter.f_${value}`),
      clear: () => {
        const next = new Set(filters.form);
        next.delete(value);
        setFilters({ ...filters, form: next });
      },
    }),
  );
  (['generic', 'reimbursable', 'coldChain', 'promo'] as const).forEach((key) => {
    if (!filters[key]) return;
    chips.push({
      key,
      label: t(`filter.pr_${key === 'coldChain' ? 'cold' : key}`),
      clear: () => setFilters({ ...filters, [key]: false }),
    });
  });

  return (
    <div className="flex min-h-full flex-col bg-ink-50 pb-28">
      <div className="bg-white px-5 pt-5 pb-3">
        <div className="flex items-center gap-2">
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl bg-ink-100 px-3 py-2.5">
            <Search className="size-4 shrink-0 text-ink-400" aria-hidden />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t('portal.search_placeholder')}
              aria-label={t('portal.search_placeholder')}
              className="min-w-0 flex-1 bg-transparent text-sm text-ink-900 placeholder:text-ink-400 focus:outline-none"
            />
            <ScanLine className="size-4 shrink-0 text-brand-600" aria-hidden />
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
                {active}
              </span>
            ) : null}
          </button>
        </div>

        {chips.length > 0 ? (
          <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
            {chips.map((chip) => (
              <button
                key={chip.key}
                type="button"
                onClick={chip.clear}
                className="flex shrink-0 items-center gap-1.5 rounded-full bg-brand-50 py-1.5 ps-3 pe-2 text-xs font-medium text-brand-700"
              >
                {chip.label}
                <X className="size-3" aria-hidden />
              </button>
            ))}
            <button
              type="button"
              onClick={() => setFilters(emptyFilters())}
              className="shrink-0 rounded-full px-2 py-1.5 text-xs font-medium text-ink-500 underline"
            >
              {t('filter.clear')}
            </button>
          </div>
        ) : null}

        <div className="mt-3 flex items-center justify-between gap-2">
          <p className="text-xs text-ink-500">
            {t('portal.products_count', { count: results.length })}
          </p>
          <label className="flex items-center gap-1.5 text-xs text-ink-500">
            {t('filter.sort')}
            <select
              value={sort}
              onChange={(event) => setSort(event.target.value as typeof sort)}
              className="rounded-lg bg-ink-100 px-2 py-1 text-xs font-medium text-ink-700 focus:outline-none"
            >
              <option value="default">{t('filter.sort_default')}</option>
              <option value="price_asc">{t('filter.sort_price_asc')}</option>
              <option value="price_desc">{t('filter.sort_price_desc')}</option>
              <option value="name">{t('filter.sort_name')}</option>
            </select>
          </label>
        </div>
      </div>

      {results.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center px-8 py-16 text-center">
          <Search className="size-7 text-ink-300" aria-hidden />
          <p className="mt-3 text-sm font-medium text-ink-700">{t('filter.no_results')}</p>
          <button
            type="button"
            onClick={() => {
              setFilters(emptyFilters());
              setQuery('');
            }}
            className="mt-4 rounded-xl bg-ink-100 px-4 py-2 text-xs font-medium text-ink-700"
          >
            {t('filter.clear')}
          </button>
        </div>
      ) : (
        <ul className="flex-1 space-y-2 px-5 pt-3">
          {results.map((product) => (
            <li
              key={product.code}
              className="flex items-center gap-3 rounded-2xl bg-white p-3 shadow-(--shadow-card)"
            >
              <PackShot product={product} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-ink-900">
                  <bdi>{product.name}</bdi>
                  {product.generic ? null : <span className="text-ink-400">®</span>}
                </p>
                <p className="truncate text-xs text-ink-600">
                  <bdi>{product.strength}</bdi>
                </p>
                <p className="truncate text-xs text-ink-400">
                  <bdi>{product.maker}</bdi>
                </p>
                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  <StockDot stock={product.stock} />
                  {product.coldChain ? (
                    <Badge tone="brand">
                      <Snowflake className="size-2.5" aria-hidden />
                      {t('filter.pr_cold')}
                    </Badge>
                  ) : null}
                  {product.promo ? (
                    <Badge tone="success">
                      <bdi>−{product.promo}%</bdi>
                    </Badge>
                  ) : null}
                </div>
                <p className="mt-1 flex items-baseline gap-2">
                  <span className="text-base font-bold text-ink-900">
                    <bdi>{money(effectivePrice(product))}</bdi>
                  </span>
                  {product.promo ? (
                    <span className="text-xs text-ink-400 line-through">
                      <bdi>{money(product.price)}</bdi>
                    </span>
                  ) : null}
                </p>
              </div>
              {cart[product.code] ? (
                <div className="flex shrink-0 items-center gap-2 rounded-full bg-ink-100 p-1">
                  <button
                    type="button"
                    aria-label="decrease"
                    onClick={() =>
                      setCart((c) => {
                        const next = { ...c };
                        if (next[product.code] <= 1) delete next[product.code];
                        else next[product.code] -= 1;
                        return next;
                      })
                    }
                    className="grid size-7 place-items-center rounded-full bg-white text-ink-600"
                  >
                    −
                  </button>
                  <span className="w-4 text-center text-sm font-semibold tabular-nums">
                    {cart[product.code]}
                  </span>
                  <button
                    type="button"
                    aria-label="increase"
                    onClick={() =>
                      setCart((c) => ({ ...c, [product.code]: (c[product.code] ?? 0) + 1 }))
                    }
                    className="grid size-7 place-items-center rounded-full bg-white text-ink-600"
                  >
                    +
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  aria-label={`add ${product.name}`}
                  disabled={product.stock === 'out'}
                  onClick={() => setCart((c) => ({ ...c, [product.code]: 1 }))}
                  className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-600 text-white disabled:bg-ink-200"
                >
                  <Plus className="size-4" aria-hidden />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {count > 0 ? (
        <div className="sticky bottom-20 mx-5 mt-3">
          <button
            type="button"
            className="flex w-full items-center justify-between rounded-2xl bg-navy-900 px-4 py-3 text-white shadow-(--shadow-raise)"
          >
            <span className="flex items-center gap-2">
              <ShoppingCart className="size-4" aria-hidden />
              <span className="text-sm font-medium">
                {t('portal.cart_items', { count })} · <bdi>{money(total)}</bdi>
              </span>
            </span>
            <span className="grid size-8 place-items-center rounded-full bg-accent-500">
              <ArrowRight className="flip-rtl size-4" aria-hidden />
            </span>
          </button>
        </div>
      ) : null}

      <FilterPanel
        open={panelOpen}
        filters={filters}
        query={query}
        onChange={setFilters}
        onClose={() => setPanelOpen(false)}
      />
    </div>
  );
}

/* -------------------------------------------------------------- tab shell */

export function PortalApp({ tab = 'home' }: { tab?: 'home' | 'search' | 'orders' }) {
  const { t } = useTranslation();
  const [active, setActive] = useState(tab);

  const tabs = [
    { key: 'home' as const, icon: Home, label: 'home' },
    { key: 'search' as const, icon: Search, label: 'search' },
    { key: 'orders' as const, icon: Package, label: 'orders', badge: 2 },
    { key: 'invoices' as const, icon: FileText, label: 'invoices' },
    { key: 'more' as const, icon: MoreHorizontal, label: 'more' },
  ];

  return (
    <div className="density-comfort relative flex h-full min-h-screen flex-col bg-ink-50">
      <div className="flex-1 overflow-y-auto">
        {active === 'search' ? (
          <PortalCatalogue />
        ) : active === 'orders' ? (
          <PortalOrders />
        ) : (
          <PortalHome />
        )}
      </div>

      <nav className="absolute inset-x-0 bottom-0 flex items-stretch border-t border-ink-200 bg-white pt-2 pb-3">
        {tabs.map((item) => {
          const Icon = item.icon;
          const on = item.key === active;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => item.key !== 'invoices' && item.key !== 'more' && setActive(item.key)}
              className="relative flex flex-1 flex-col items-center gap-1"
            >
              <span className="relative">
                <Icon
                  className={cn('size-5', on ? 'text-brand-600' : 'text-ink-400')}
                  aria-hidden
                />
                {item.badge ? (
                  <span className="absolute -top-1.5 -end-2 grid size-4 place-items-center rounded-full bg-danger-500 text-[0.5rem] font-bold text-white">
                    {item.badge}
                  </span>
                ) : null}
              </span>
              <span
                className={cn(
                  'text-[0.625rem]',
                  on ? 'font-semibold text-brand-600' : 'text-ink-400',
                )}
              >
                {t(`portal.${item.label}`)}
              </span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
