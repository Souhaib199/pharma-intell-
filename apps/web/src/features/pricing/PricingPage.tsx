import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Scale, ShieldAlert, TrendingDown } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, pct } from '../../lib/format';
import { Button } from '../../components/ui/primitives';
import {
  DEFAULT_EXPIRY_POLICY,
  DEFAULT_MARGIN_POLICY,
  type MarginBasis,
  type Origin,
  compareBases,
  computeMargin,
  expiryLadder,
} from './pricing-data';

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="block text-xs font-medium text-ink-700">{label}</span>
      {hint ? <span className="mt-0.5 block text-[0.6875rem] text-ink-400">{hint}</span> : null}
      <span className="mt-1.5 block">{children}</span>
    </label>
  );
}

const INPUT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-500';

function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (next: T) => void;
}) {
  return (
    <span className="flex gap-0.5 rounded-lg bg-ink-100 p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          aria-pressed={option.value === value}
          className={cn(
            'h-8 flex-1 rounded-md px-2 text-xs font-medium transition-colors',
            option.value === value ? 'bg-navy-950 text-white' : 'text-ink-600 hover:bg-white/60',
          )}
        >
          {option.label}
        </button>
      ))}
    </span>
  );
}

export function PricingPage() {
  const { t } = useTranslation();
  const [purchasePrice, setPurchasePrice] = useState(620);
  const [origin, setOrigin] = useState<Origin>('local');
  const [category, setCategory] = useState('medicine');
  const [criteria, setCriteria] = useState(0);
  const [dormant, setDormant] = useState(0);
  const [basis, setBasis] = useState<MarginBasis>('cost_markup');

  const input = useMemo(
    () => ({
      purchasePrice,
      origin,
      category,
      criteriaMet: criteria,
      daysDormant: dormant > 0 ? dormant : null,
    }),
    [purchasePrice, origin, category, criteria, dormant],
  );

  const result = useMemo(
    () => computeMargin(input, { ...DEFAULT_MARGIN_POLICY, basis }),
    [input, basis],
  );
  const both = useMemo(() => compareBases(input), [input]);
  const ladder = useMemo(
    () => expiryLadder(90, result.sellingPrice, purchasePrice, DEFAULT_EXPIRY_POLICY),
    [result.sellingPrice, purchasePrice],
  );
  // Once the floor bites the price stops moving, and six identical rows
  // say less than one row that says so. On a regulated line capped at 10%
  // that happens at the first step, which is itself the finding: there is
  // almost no room to clear short-dated stock on a capped product.
  const shown = useMemo(() => {
    const firstFloored = ladder.findIndex((rung) => rung.floored);
    return firstFloored < 0 ? ladder : ladder.slice(0, firstFloored + 1);
  }, [ladder]);
  const flattenedFrom = shown.length < ladder.length ? ladder[ladder.length - 1] : null;

  return (
    <div className="space-y-4">
      {/* The question that is actually blocking the business, at the top of
          the screen, with both answers priced. */}
      <section className="overflow-hidden rounded-(--radius-card) bg-navy-950 shadow-(--shadow-card)">
        <div className="flex flex-wrap items-start justify-between gap-4 px-5 py-4">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Scale className="size-4 shrink-0 text-brand-400" aria-hidden />
              {t('pricing.basis_question')}
            </h2>
            <p className="mt-1 max-w-md text-xs text-white/55">{t('pricing.basis_hint')}</p>
          </div>
          <div className="flex items-end gap-5">
            {(
              [
                ['cost_markup', both.cost_markup],
                ['sale_margin', both.sale_margin],
              ] as const
            ).map(([key, value]) => (
              <button
                key={key}
                type="button"
                onClick={() => setBasis(key)}
                aria-pressed={basis === key}
                className={cn(
                  'rounded-lg px-3 py-2 text-start transition-colors',
                  basis === key ? 'bg-white/12 ring-1 ring-white/25' : 'hover:bg-white/5',
                )}
              >
                <span className="block text-[0.6875rem] text-white/55">
                  {t(`pricing.basis_${key === 'cost_markup' ? 'markup' : 'margin'}`)}
                </span>
                <span className="mt-0.5 block text-xl leading-none font-semibold text-white tabular-nums">
                  <bdi>{money(value)}</bdi>
                </span>
              </button>
            ))}
            <div className="pb-1">
              <span className="block text-[0.6875rem] text-white/55">
                {t('pricing.difference')}
              </span>
              <span className="mt-0.5 block text-sm font-semibold text-warn-500 tabular-nums">
                <bdi>{money(both.difference)}</bdi>
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-[20rem_1fr]">
        <section className="space-y-4 rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
          <Field label={t('pricing.purchase_price')}>
            <input
              type="number"
              min={1}
              value={purchasePrice}
              onChange={(event) => setPurchasePrice(Number(event.target.value) || 0)}
              className={cn(INPUT, 'tabular-nums')}
              dir="ltr"
            />
          </Field>

          <Field label={t('pricing.origin')}>
            <Segmented
              value={origin}
              onChange={setOrigin}
              options={[
                { value: 'local', label: t('pricing.local') },
                { value: 'imported', label: t('pricing.imported') },
              ]}
            />
          </Field>

          <Field label={t('pricing.category')}>
            <select
              value={category}
              onChange={(event) => setCategory(event.target.value)}
              className={INPUT}
            >
              <option value="medicine">medicine</option>
              <option value="parapharmacy">parapharmacy</option>
              <option value="supplement">supplement</option>
              <option value="medical_device">medical_device</option>
            </select>
          </Field>

          <Field label={t('pricing.criteria')} hint={t('pricing.criteria_hint')}>
            <input
              type="range"
              min={0}
              max={4}
              value={criteria}
              onChange={(event) => setCriteria(Number(event.target.value))}
              className="w-full accent-brand-600"
              dir="ltr"
            />
            <span className="mt-1 block text-xs text-ink-500 tabular-nums">
              <bdi>
                {criteria} · +{pct(DEFAULT_MARGIN_POLICY.criterionRate * criteria)}
              </bdi>
            </span>
          </Field>

          <Field label={t('pricing.dormant_days')}>
            <input
              type="number"
              min={0}
              max={365}
              value={dormant}
              onChange={(event) => setDormant(Number(event.target.value) || 0)}
              className={cn(INPUT, 'tabular-nums')}
              dir="ltr"
            />
          </Field>
        </section>

        <div className="space-y-4">
          <section className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
            <div className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
              {(
                [
                  ['pricing.selling_price', money(result.sellingPrice), 'text-ink-900 text-2xl'],
                  ['pricing.profit', money(result.grossProfit), 'text-accent-700 text-2xl'],
                  ['pricing.rate_applied', pct(result.appliedRate), 'text-ink-900 text-2xl'],
                  ['owner.margin', pct(result.marginOnSale), 'text-ink-500 text-2xl'],
                ] as const
              ).map(([key, value, tone]) => (
                <div key={key}>
                  <p className="truncate text-xs text-ink-500">{t(key)}</p>
                  <p className={cn('mt-1 leading-none font-semibold tabular-nums', tone)}>
                    <bdi>{value}</bdi>
                  </p>
                </div>
              ))}
            </div>

            {result.cappedByRegulation ? (
              <p className="mt-4 flex items-start gap-2 rounded-lg bg-warn-100 px-3 py-2 text-xs text-warn-700">
                <ShieldAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>
                  {t('pricing.capped')} — {t('pricing.rate_wanted')}{' '}
                  <bdi className="font-semibold">{pct(result.requestedRate)}</bdi>,{' '}
                  {t('pricing.ceiling')}{' '}
                  <bdi className="font-semibold">{pct(result.ceilingRate ?? 0)}</bdi>
                </span>
              </p>
            ) : null}
            {result.reducedForDormancy ? (
              <p className="mt-2 flex items-start gap-2 rounded-lg bg-ink-50 px-3 py-2 text-xs text-ink-600">
                <TrendingDown className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                {t('owner.slowest')} — {pct(result.requestedRate)} → {pct(result.appliedRate)}
              </p>
            ) : null}
          </section>

          {/* The ladder, with the margin left at every rung. A single
              percentage in a settings field tells the owner nothing. */}
          <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
            <header className="border-b border-ink-100 px-5 py-3">
              <h2 className="text-sm font-semibold text-ink-900">{t('pricing.expiry_title')}</h2>
            </header>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[34rem]">
                <thead>
                  <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                    <th className="px-5 py-2 text-start font-medium">{t('pricing.days_left')}</th>
                    <th className="px-3 py-2 text-start font-medium">{t('pricing.step')}</th>
                    <th className="px-3 py-2 text-end font-medium">{t('pricing.discount')}</th>
                    <th className="px-3 py-2 text-end font-medium">{t('pricing.price')}</th>
                    <th className="px-5 py-2 text-end font-medium">{t('pricing.margin_kept')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100">
                  {shown.map((rung) => (
                    <tr key={rung.daysRemaining} className={cn(rung.floored && 'bg-ink-50')}>
                      <td className="px-5 py-2 text-xs text-ink-700 tabular-nums">
                        <bdi>{rung.daysRemaining}</bdi>
                      </td>
                      <td className="px-3 py-2 text-xs text-ink-400 tabular-nums">
                        <bdi>{rung.steps}</bdi>
                      </td>
                      <td className="px-3 py-2 text-end text-xs text-ink-700 tabular-nums">
                        <bdi>{pct(rung.discountRate)}</bdi>
                      </td>
                      <td className="px-3 py-2 text-end text-xs font-medium text-ink-900 tabular-nums">
                        <bdi>{money(rung.price)}</bdi>
                      </td>
                      <td className="px-5 py-2 text-end text-xs tabular-nums">
                        <bdi
                          className={cn(
                            rung.marginKept <= 0 ? 'text-sev-critical' : 'text-ink-500',
                          )}
                        >
                          {money(rung.marginKept)}
                        </bdi>
                        {rung.floored ? (
                          <span className="ms-2 text-[0.625rem] text-ink-400">
                            {t('pricing.floored')}
                          </span>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
                {flattenedFrom ? (
                  <tfoot>
                    <tr className="border-t border-ink-200 bg-ink-50">
                      <td className="px-5 py-2 text-xs text-ink-500 tabular-nums">
                        <bdi>{flattenedFrom.daysRemaining}</bdi>
                      </td>
                      <td colSpan={4} className="px-3 py-2 text-xs text-ink-500">
                        {t('pricing.floor_reached_note')}
                      </td>
                    </tr>
                  </tfoot>
                ) : null}
              </table>
            </div>
            <div className="border-t border-ink-100 px-5 py-3">
              <Button size="sm" variant="secondary">
                {t('common.save')}
              </Button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
