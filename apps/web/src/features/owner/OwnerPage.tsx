import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Loader2, Lock, TrendingUp } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, pct, qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { signInErrorMessage } from '../auth/errors';
import {
  type Overview,
  type ProductRow,
  heldUnits,
  sellableShare,
  toOverview,
  toProductRow,
} from './owner-data';

/**
 * What the owner asks on a Monday: what is sellable, what is owed, what is
 * standing still, and what is going wrong.
 *
 * Every number here is one the server computed. The screen previously
 * carried a month's revenue, a receivables total and a staff league table,
 * all invented — on the one screen whose whole purpose is to be believed.
 *
 * Staff performance is absent rather than estimated. A score built on a few
 * weeks of action history ranks people by which queue they were given, and
 * the first thing a ranked team learns is to stop raising problems — which
 * destroys the data the ranking is made of.
 */

function Tile({
  label,
  value,
  sub,
  tone = 'text-ink-900',
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: string;
}) {
  return (
    <div className="px-4 py-3">
      <p className="truncate text-xs text-ink-500">{label}</p>
      <p className={cn('mt-1 text-2xl leading-none font-semibold tabular-nums', tone)}>
        <bdi>{value}</bdi>
      </p>
      {sub ? (
        <p className="mt-1 truncate text-[0.6875rem] text-ink-400">
          <bdi>{sub}</bdi>
        </p>
      ) : null}
    </div>
  );
}

/**
 * Stock on hand, split by what an order can actually reach.
 *
 * A bar rather than two numbers, because the proportion is the finding:
 * half a warehouse that cannot be sold does not look like half until it is
 * drawn that way.
 */
function GateBar({ overview }: { overview: Overview }) {
  const { t } = useTranslation();
  const total = Math.max(overview.physicalUnits, 1);
  const parts = [
    { key: 'sellable', units: overview.sellableUnits, className: 'bg-accent-500' },
    { key: 'reserved', units: overview.reservedUnits, className: 'bg-brand-500' },
    { key: 'quarantined', units: overview.quarantinedUnits, className: 'bg-warn-500' },
    { key: 'rejected', units: overview.rejectedUnits, className: 'bg-sev-critical' },
  ].filter((part) => part.units > 0);

  return (
    <section className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-sm font-semibold text-ink-900">{t('owner.gate_bar_title')}</h2>
        <p className="text-xs text-ink-500">
          <bdi className="font-medium text-ink-900 tabular-nums">
            {pct(sellableShare(overview))}
          </bdi>{' '}
          {t('owner.gate_bar_sellable_share')}
        </p>
      </div>

      <div className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-ink-100">
        {parts.map((part) => (
          <span
            key={part.key}
            className={part.className}
            style={{ width: `${(part.units / total) * 100}%` }}
            aria-hidden
          />
        ))}
      </div>

      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-2">
        {parts.map((part) => (
          <div key={part.key} className="flex items-center gap-2">
            <span className={cn('size-2 shrink-0 rounded-full', part.className)} aria-hidden />
            <dt className="text-[0.6875rem] text-ink-500">{t(`owner.gate_${part.key}`)}</dt>
            <dd className="text-xs font-medium text-ink-900 tabular-nums">
              <bdi>{qty(part.units)}</bdi>
            </dd>
          </div>
        ))}
      </dl>

      {heldUnits(overview) > 0 ? (
        <p className="mt-3 border-t border-ink-100 pt-3 text-xs text-ink-600">
          <bdi className="font-semibold text-warn-700 tabular-nums">{qty(heldUnits(overview))}</bdi>{' '}
          {t('owner.gate_bar_held')}
        </p>
      ) : null}
    </section>
  );
}

function ProductTable({ rows }: { rows: ProductRow[] }) {
  const { t } = useTranslation();
  return (
    <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
      <header className="flex items-center gap-2 border-b border-ink-100 px-5 py-3">
        <TrendingUp className="size-3.5 shrink-0 text-accent-600" aria-hidden />
        <h2 className="text-sm font-semibold text-ink-900">{t('owner.movers')}</h2>
      </header>
      {rows.length === 0 ? (
        <p className="px-5 py-10 text-center text-xs text-ink-400">{t('owner.movers_empty')}</p>
      ) : (
        <ul className="divide-y divide-ink-100">
          {rows.map((row) => (
            <li key={row.id} className="flex items-center gap-4 px-5 py-2.5">
              <div className="min-w-0 flex-1">
                <p dir="auto" className="truncate text-xs font-medium text-ink-900">
                  {row.name}
                </p>
                <p className="code mt-0.5 truncate text-[0.6875rem] text-ink-400">
                  <bdi>{row.code}</bdi>
                </p>
              </div>
              <div className="w-20 shrink-0 text-end">
                <p className="text-xs text-ink-700 tabular-nums">
                  <bdi>{qty(row.ordered)}</bdi>
                </p>
                <p className="text-[0.6875rem] text-ink-400">{t('owner.units_sold')}</p>
              </div>
              <div className="w-16 shrink-0 text-end">
                <p className="text-xs text-ink-700 tabular-nums">
                  <bdi>{qty(row.pharmacies)}</bdi>
                </p>
                <p className="text-[0.6875rem] text-ink-400">{t('owner.pharmacies')}</p>
              </div>
              <div className="w-28 shrink-0 text-end text-xs text-ink-900 tabular-nums">
                <bdi>{money(row.value)}</bdi>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Said plainly, rather than filled with plausible names and percentages. */
function StaffNotYet() {
  const { t } = useTranslation();
  return (
    <section className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900">
        <Lock className="size-3.5 shrink-0 text-ink-400" aria-hidden />
        {t('owner.staff')}
      </h2>
      <p className="mt-2 max-w-prose text-xs leading-relaxed text-ink-500">
        {t('owner.staff_not_yet')}
      </p>
    </section>
  );
}

export function OwnerPage() {
  const { t } = useTranslation();

  const overviewQuery = useQuery({
    queryKey: ['intelligence', 'overview'],
    queryFn: async () => toOverview(await api.get('/api/v1/intelligence/overview')),
  });

  const actionsQuery = useQuery({
    queryKey: ['actions', 'summary'],
    queryFn: () => api.get('/api/v1/actions/summary'),
  });

  const productsQuery = useQuery({
    queryKey: ['intelligence', 'products'],
    queryFn: async () =>
      ((await api.get('/api/v1/intelligence/products', { limit: 6 })) as unknown[]).map((row) =>
        toProductRow(row as Parameters<typeof toProductRow>[0]),
      ),
  });

  if (overviewQuery.isPending) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  if (overviewQuery.error || !overviewQuery.data) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
        <p dir="auto" className="mt-1 text-xs text-ink-500">
          {signInErrorMessage(overviewQuery.error, t)}
        </p>
      </div>
    );
  }

  const overview = overviewQuery.data;
  const actions = actionsQuery.data as
    | {
        open: number;
        overdue: number;
        critical: number;
        awaiting_review: number;
        closed_this_week: number;
      }
    | undefined;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 divide-ink-200 overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card) sm:grid-cols-4 sm:divide-x rtl:sm:divide-x-reverse">
        <Tile
          label={t('owner.confirmed_value')}
          value={money(overview.confirmedValue)}
          sub={t('owner.orders_count', { count: overview.confirmedOrders })}
        />
        <Tile
          label={t('owner.receivables')}
          value={money(overview.outstandingReceivables)}
          sub={
            overview.overdueReceivables > 0
              ? `${t('owner.overdue')} ${money(overview.overdueReceivables)}`
              : undefined
          }
          tone={overview.overdueReceivables > 0 ? 'text-warn-700' : 'text-ink-900'}
        />
        <Tile
          label={t('owner.sellable_units')}
          value={qty(overview.sellableUnits)}
          sub={`${t('owner.of_physical')} ${qty(overview.physicalUnits)}`}
          tone="text-accent-700"
        />
        <Tile
          label={t('owner.ordering_pharmacies')}
          value={qty(overview.orderingPharmacies)}
          sub={`${t('owner.of_active')} ${qty(overview.activePharmacies)}`}
        />
      </div>

      {/* The Action queue is the owner's early warning, so it sits above the
          sales figures: a cold-room excursion matters more this morning than
          last month's margin. */}
      <section className="overflow-hidden rounded-(--radius-card) bg-navy-950 shadow-(--shadow-card)">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4">
          {(
            [
              ['actions.tile_overdue', actions?.overdue, 'text-white'],
              ['actions.tile_critical', actions?.critical, 'text-sev-critical'],
              ['actions.tile_review', actions?.awaiting_review, 'text-warn-500'],
              ['actions.tile_closed_week', actions?.closed_this_week, 'text-accent-400'],
            ] as const
          ).map(([label, value, tone]) => (
            <div key={label}>
              <p className="text-xs text-white/55">{t(label)}</p>
              <p
                className={cn(
                  'mt-0.5 text-[1.75rem] leading-none font-semibold tabular-nums',
                  tone,
                )}
              >
                <bdi>{value === undefined ? '—' : qty(value)}</bdi>
              </p>
            </div>
          ))}
        </div>
      </section>

      <GateBar overview={overview} />

      <ProductTable rows={productsQuery.data ?? []} />

      <StaffNotYet />
    </div>
  );
}
