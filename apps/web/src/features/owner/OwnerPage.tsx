import { useTranslation } from 'react-i18next';
import { ArrowDown, ArrowUp, RotateCcw } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, pct, qty } from '../../lib/format';
import { summarise } from '../actions/action-data';
import { demoActions } from '../actions/demo-actions';

/**
 * What the owner asks on a Monday: what came in, what is owed, what is
 * sitting still, and who is clearing their work.
 *
 * The staff panel reports rates and never a league table. A score built on
 * six weeks of Action history ranks people by which queue they happened to
 * be given, and the first thing a ranked team learns is to stop raising
 * problems — which destroys the data the ranking is made of.
 */

const MOVERS = [
  { name: 'Doliprane 1000 mg', code: 'SAI-PAR-1000', units: 4820, cover: 11, margin: 0.2 },
  { name: 'Amoxicilline 500 mg', code: 'SAI-AMX-500', units: 3140, cover: 18, margin: 0.22 },
  { name: 'Ventoline 100 µg', code: 'GSK-VEN-100', units: 1960, cover: 9, margin: 0.24 },
  { name: 'Insuline Lantus SoloStar', code: 'SAN-LAN-100', units: 1480, cover: 6, margin: 0.1 },
];

const SLOW = [
  { name: 'Sirop vitamine C 150 ml', code: 'BIO-VTC-150', units: 40, cover: 212, margin: 0.28 },
  { name: 'Bandes de contention 10 cm', code: 'MED-BND-10', units: 28, cover: 184, margin: 0.3 },
  { name: 'Thermomètre frontal', code: 'MED-THF-01', units: 12, cover: 410, margin: 0.3 },
];

const STAFF = [
  { name: 'Dr. Amina Belkacem', role: 'quality_pharmacist', closed: 34, onTime: 0.94, reopened: 1 },
  { name: 'Karim Hadji', role: 'comptable', closed: 51, onTime: 0.88, reopened: 3 },
  { name: 'Yacine Mebarki', role: 'warehouse', closed: 42, onTime: 0.81, reopened: 2 },
  { name: 'Nadia Chérif', role: 'order_desk', closed: 67, onTime: 0.91, reopened: 2 },
];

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

function MoverTable({
  title,
  rows,
  direction,
}: {
  title: string;
  rows: typeof MOVERS;
  direction: 'fast' | 'slow';
}) {
  const { t } = useTranslation();
  const Icon = direction === 'fast' ? ArrowUp : ArrowDown;
  return (
    <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
      <header className="flex items-center gap-2 border-b border-ink-100 px-5 py-3">
        <Icon
          className={cn(
            'size-3.5 shrink-0',
            direction === 'fast' ? 'text-accent-600' : 'text-warn-500',
          )}
          aria-hidden
        />
        <h2 className="text-sm font-semibold text-ink-900">{title}</h2>
      </header>
      <ul className="divide-y divide-ink-100">
        {rows.map((row) => (
          <li key={row.code} className="flex items-center gap-4 px-5 py-2.5">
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
                <bdi>{qty(row.units)}</bdi>
              </p>
              <p className="text-[0.6875rem] text-ink-400">{t('owner.units_sold')}</p>
            </div>
            <div className="w-20 shrink-0 text-end">
              <p
                className={cn(
                  'text-xs tabular-nums',
                  row.cover <= 10
                    ? 'font-semibold text-sev-critical'
                    : row.cover > 120
                      ? 'text-warn-700'
                      : 'text-ink-700',
                )}
              >
                <bdi>{row.cover}</bdi>
              </p>
              <p className="text-[0.6875rem] text-ink-400">{t('owner.days_cover')}</p>
            </div>
            <div className="w-16 shrink-0 text-end text-xs text-ink-500 tabular-nums">
              <bdi>{pct(row.margin)}</bdi>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function OwnerPage() {
  const { t } = useTranslation();
  const summary = summarise(demoActions(), Date.now());
  const reorder = MOVERS.filter((row) => row.cover <= 12);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 divide-ink-200 overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card) sm:grid-cols-4 sm:divide-x rtl:sm:divide-x-reverse">
        <Tile label={t('owner.revenue_30d')} value={money(18420000)} />
        <Tile
          label={t('owner.gross_profit')}
          value={money(3410000)}
          sub={pct(0.185)}
          tone="text-accent-700"
        />
        <Tile
          label={t('owner.receivables')}
          value={money(6280000)}
          sub={`${t('actions.late_by', { value: `52 ${t('common.unit_day')}` })} — ${money(318400)}`}
          tone="text-warn-700"
        />
        <Tile label={t('owner.stock_value')} value={money(24900000)} />
      </div>

      {/* The Action queue is the owner's early warning, so it sits above the
          sales figures: a cold-room excursion matters more this morning than
          last month's margin. */}
      <section className="overflow-hidden rounded-(--radius-card) bg-navy-950 shadow-(--shadow-card)">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4">
          <div>
            <p className="text-xs text-white/55">{t('actions.tile_overdue')}</p>
            <p className="mt-0.5 text-[1.75rem] leading-none font-semibold text-white tabular-nums">
              <bdi>{qty(summary.overdue)}</bdi>
            </p>
          </div>
          <div>
            <p className="text-xs text-white/55">{t('actions.tile_critical')}</p>
            <p className="mt-0.5 text-[1.75rem] leading-none font-semibold text-sev-critical tabular-nums">
              <bdi>{qty(summary.critical)}</bdi>
            </p>
          </div>
          <div>
            <p className="text-xs text-white/55">{t('actions.tile_review')}</p>
            <p className="mt-0.5 text-[1.75rem] leading-none font-semibold text-warn-500 tabular-nums">
              <bdi>{qty(summary.awaitingReview)}</bdi>
            </p>
          </div>
          <div>
            <p className="text-xs text-white/55">{t('actions.tile_closed_week')}</p>
            <p className="mt-0.5 text-[1.75rem] leading-none font-semibold text-accent-400 tabular-nums">
              <bdi>{qty(summary.closedThisWeek)}</bdi>
            </p>
          </div>
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-2">
        <MoverTable title={t('owner.fastest')} rows={MOVERS} direction="fast" />
        <MoverTable title={t('owner.slowest')} rows={SLOW} direction="slow" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_24rem]">
        <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
          <header className="border-b border-ink-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-ink-900">{t('owner.staff')}</h2>
            {/* Said on the screen, not just in the code: rates, not a
                league table. */}
            <p className="mt-0.5 text-[0.6875rem] text-ink-400">{t('actions.subtitle')}</p>
          </header>
          <ul className="divide-y divide-ink-100">
            {STAFF.map((person) => (
              <li key={person.name} className="flex items-center gap-4 px-5 py-2.5">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-ink-100 text-[0.625rem] font-semibold text-ink-600">
                  <bdi>
                    {person.name
                      .replace(/^Dr\.?\s+/i, '')
                      .split(/\s+/)
                      .map((part) => part[0])
                      .slice(0, 2)
                      .join('')}
                  </bdi>
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-medium text-ink-900">
                    <bdi>{person.name}</bdi>
                  </p>
                  <p className="truncate text-[0.6875rem] text-ink-400">
                    {t(`role.${person.role}`)}
                  </p>
                </div>
                <div className="w-24 shrink-0 text-end">
                  <p
                    className={cn(
                      'text-xs tabular-nums',
                      person.onTime >= 0.9 ? 'text-accent-700' : 'text-warn-700',
                    )}
                  >
                    <bdi>{pct(person.onTime)}</bdi>
                  </p>
                  <p className="text-[0.6875rem] text-ink-400">{t('owner.closed_on_time')}</p>
                </div>
                <div className="w-14 shrink-0 text-end">
                  <p className="flex items-center justify-end gap-1 text-xs text-ink-600 tabular-nums">
                    <RotateCcw className="size-3 text-ink-300" aria-hidden />
                    <bdi>{person.reopened}</bdi>
                  </p>
                  <p className="text-[0.6875rem] text-ink-400">{t('owner.reopened')}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
          <header className="border-b border-ink-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-ink-900">{t('owner.repurchase')}</h2>
          </header>
          {reorder.length === 0 ? (
            <p className="px-5 py-8 text-center text-xs text-ink-500">{t('owner.no_data')}</p>
          ) : (
            <ul className="divide-y divide-ink-100">
              {reorder.map((row) => (
                <li key={row.code} className="relative px-5 py-2.5 ps-6">
                  <span
                    className="absolute inset-y-0 start-0 w-[3px] bg-sev-critical"
                    aria-hidden
                  />
                  <p dir="auto" className="truncate text-xs font-medium text-ink-900">
                    {row.name}
                  </p>
                  <p className="mt-0.5 text-[0.6875rem] text-sev-critical tabular-nums">
                    <bdi>
                      {row.cover} {t('owner.days_cover')}
                    </bdi>
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
