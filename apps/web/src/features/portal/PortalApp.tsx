import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Bell,
  ChevronRight,
  FileText,
  Headphones,
  Home,
  Loader2,
  MoreHorizontal,
  Package,
  Search,
  ShoppingCart,
} from 'lucide-react';

import { cn } from '../../lib/cn';
import { useQuery } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import { PortalOrders } from './PortalOrders';
import { PortalInvoices } from './PortalInvoices';
import { PortalCatalogue } from './PortalCatalogue';

/** Only what the home strip reads; PortalOrders has the full shape. */
type PortalOrderRow = {
  id: string;
  order_number: string;
  status: string;
  total_amount: number | string | null;
};
import { money } from '../../lib/format';
import { Badge } from '../../components/ui/primitives';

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

/* ------------------------------------------------------------------- home */

function PortalHome() {
  const { t } = useTranslation();
  // Real orders, or an honest empty state. A pharmacy that has never
  // ordered should see that, not two invented deliveries.
  const recent = useQuery({
    queryKey: ['portal', 'orders', 'recent'],
    queryFn: () => api.get('/api/v1/portal/orders', { page: 1, page_size: 3 }),
  });
  const orders = ((recent.data as { items?: PortalOrderRow[] } | undefined)?.items ??
    []) as PortalOrderRow[];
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

        {recent.isPending ? (
          <p className="mt-4 flex items-center gap-2 text-xs text-ink-500">
            <Loader2 className="size-3.5 animate-spin" aria-hidden />
            {t('common.loading')}
          </p>
        ) : orders.length === 0 ? (
          <p className="mt-4 rounded-2xl bg-white px-4 py-8 text-center text-xs text-ink-500 shadow-(--shadow-card)">
            {t('portal.no_orders_yet')}
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {orders.map((order) => (
              <li
                key={order.id}
                className="flex items-center gap-3 rounded-2xl bg-white p-3 shadow-(--shadow-card)"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-ink-900">
                    <bdi>{order.order_number}</bdi>
                  </p>
                  <p className="mt-0.5 truncate text-xs text-ink-500">
                    <bdi>{money(order.total_amount ?? 0)}</bdi>
                  </p>
                </div>
                <Badge tone={order.status === 'delivered' ? 'success' : 'brand'}>
                  {t(`status.${order.status}`, { defaultValue: order.status })}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- catalogue */

/* -------------------------------------------------------------- tab shell */

export function PortalApp({ tab = 'home' }: { tab?: 'home' | 'search' | 'orders' | 'invoices' }) {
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
        ) : active === 'invoices' ? (
          <PortalInvoices />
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
              onClick={() => item.key !== 'more' && setActive(item.key)}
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
