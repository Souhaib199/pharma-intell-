import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Check, ChevronDown, X } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money } from '../../lib/format';
import {
  CATALOGUE,
  type CatalogueProduct,
  type Filters,
  type Form,
  PRICE_MAX,
  PRICE_MIN,
  isOpenMax,
  priceToSlider,
  sliderToPrice,
  type Therapeutic,
  applyFilters,
  countActive,
  emptyFilters,
  facetCount,
} from './catalogue-data';

const THERAPEUTIC: Therapeutic[] = ['antibio', 'cardio', 'pain', 'gastro', 'diabeto', 'respi'];
const FORMS: Form[] = ['tablet', 'capsule', 'syrup', 'injectable', 'inhaler', 'cream'];
const MAKERS = [...new Set(CATALOGUE.map((p) => p.maker))].sort();

function Section({
  title,
  children,
  defaultOpen = true,
}: {
  title: string;
  children: React.ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="border-b border-ink-100 px-5 py-3.5">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2"
      >
        <span className="text-sm font-semibold text-ink-900">{title}</span>
        <ChevronDown
          className={cn('size-4 text-ink-400 transition-transform', open && 'rotate-180')}
          aria-hidden
        />
      </button>
      {open ? <div className="mt-3 space-y-0.5">{children}</div> : null}
    </div>
  );
}

function CheckRow({
  label,
  count,
  checked,
  onToggle,
}: {
  label: string;
  count: number;
  checked: boolean;
  onToggle: () => void;
}) {
  const disabled = count === 0 && !checked;
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled}
      aria-pressed={checked}
      className={cn(
        'flex w-full items-center gap-2.5 rounded-lg px-1.5 py-2 text-start',
        disabled ? 'cursor-not-allowed opacity-40' : 'hover:bg-ink-50',
      )}
    >
      <span
        className={cn(
          'grid size-[1.125rem] shrink-0 place-items-center rounded-[0.3rem] transition-colors',
          checked ? 'bg-brand-600' : 'bg-white ring-1 ring-ink-300',
        )}
      >
        {checked ? <Check className="size-3 text-white" strokeWidth={3} aria-hidden /> : null}
      </span>
      <span className="min-w-0 flex-1 truncate text-sm text-ink-700">{label}</span>
      <span className="shrink-0 rounded-md bg-ink-100 px-1.5 text-[0.6875rem] leading-5 font-medium text-ink-500 tabular-nums">
        {count}
      </span>
    </button>
  );
}

/**
 * Dual range over a piecewise scale, with the top of the track meaning
 * "no maximum". Typed inputs sit beside it, because a pharmacist who wants
 * everything under 1 500 should not have to aim at a thumb.
 */
function PriceRange({
  min,
  max,
  onChange,
}: {
  min: number;
  max: number;
  onChange: (min: number, max: number) => void;
}) {
  const { t } = useTranslation();
  const left = priceToSlider(min) * 100;
  const right = priceToSlider(max) * 100;
  const STEPS = 1000;

  return (
    <div>
      <div className="flex items-end justify-between gap-2" dir="ltr">
        <label className="min-w-0 flex-1">
          <span className="block text-[0.6875rem] text-ink-500">{t('filter.min')}</span>
          <input
            type="number"
            inputMode="numeric"
            min={PRICE_MIN}
            max={PRICE_MAX}
            value={min}
            onChange={(e) => onChange(Math.min(Number(e.target.value) || 0, max), max)}
            className="mt-0.5 w-full rounded-lg bg-ink-100 px-2 py-1.5 text-sm font-semibold text-ink-900 tabular-nums focus:outline-none"
          />
        </label>
        <span className="pb-2 text-ink-300">—</span>
        <label className="min-w-0 flex-1">
          <span className="block text-[0.6875rem] text-ink-500">{t('filter.max')}</span>
          <input
            type="number"
            inputMode="numeric"
            min={PRICE_MIN}
            max={PRICE_MAX}
            value={max}
            onChange={(e) => onChange(min, Math.max(Number(e.target.value) || 0, min))}
            className="mt-0.5 w-full rounded-lg bg-ink-100 px-2 py-1.5 text-sm font-semibold text-ink-900 tabular-nums focus:outline-none"
          />
        </label>
      </div>

      <p className="mt-1.5 text-[0.6875rem] text-ink-500">
        <bdi>{money(min)}</bdi>
        {' — '}
        <bdi>{isOpenMax(max) ? t('filter.no_max') : money(max)}</bdi>
      </p>

      <div className="relative mt-3 h-5" dir="ltr">
        <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-ink-200" />
        <div
          className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-brand-600"
          style={{ left: `${left}%`, width: `${Math.max(right - left, 0)}%` }}
        />
        <input
          type="range"
          aria-label={t('filter.min')}
          min={0}
          max={STEPS}
          value={Math.round(priceToSlider(min) * STEPS)}
          onChange={(e) => {
            const next = sliderToPrice(Number(e.target.value) / STEPS);
            onChange(Math.min(next, max), max);
          }}
          className="pointer-events-none absolute inset-0 w-full appearance-none bg-transparent [&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:size-5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-brand-600 [&::-webkit-slider-thumb]:bg-white"
        />
        <input
          type="range"
          aria-label={t('filter.max')}
          min={0}
          max={STEPS}
          value={Math.round(priceToSlider(max) * STEPS)}
          onChange={(e) => {
            const next = sliderToPrice(Number(e.target.value) / STEPS);
            onChange(min, Math.max(next, min));
          }}
          className="pointer-events-none absolute inset-0 w-full appearance-none bg-transparent [&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:size-5 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-brand-600 [&::-webkit-slider-thumb]:bg-white"
        />
      </div>
    </div>
  );
}

export function FilterPanel({
  open,
  filters,
  query,
  onChange,
  onClose,
}: {
  open: boolean;
  filters: Filters;
  query: string;
  onChange: (next: Filters) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const results = applyFilters(CATALOGUE, filters, query).length;
  const active = countActive(filters);

  function toggleSet<T>(set: Set<T>, value: T): Set<T> {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    return next;
  }

  const count = (group: keyof Filters, predicate: (p: CatalogueProduct) => boolean) =>
    facetCount(CATALOGUE, filters, group, predicate, query);

  return (
    <div
      className={cn(
        'fixed inset-0 z-50 transition-opacity',
        open ? 'opacity-100' : 'pointer-events-none opacity-0',
      )}
      role="dialog"
      aria-modal="true"
      aria-label={t('filter.title')}
    >
      <button
        type="button"
        tabIndex={-1}
        aria-label="close"
        onClick={onClose}
        className="absolute inset-0 bg-navy-950/40"
      />

      <aside
        className={cn(
          'absolute inset-y-0 start-0 flex w-[88%] max-w-sm flex-col bg-white shadow-(--shadow-raise)',
          'transition-transform duration-200',
          open ? 'translate-x-0' : 'ltr:-translate-x-full rtl:translate-x-full',
        )}
      >
        <header className="flex items-center justify-between border-b border-ink-100 px-5 py-4">
          <h2 className="text-base font-semibold text-ink-900">{t('filter.title')}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="close"
            className="grid size-8 place-items-center rounded-full bg-ink-100 text-ink-600"
          >
            <X className="size-4" aria-hidden />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto">
          <Section title={t('filter.therapeutic')}>
            {active > 0 ? (
              <button
                type="button"
                onClick={() => onChange(emptyFilters())}
                className="mb-1 block px-1.5 text-xs font-medium text-brand-600 underline"
              >
                {t('filter.clear_all')}
              </button>
            ) : null}
            {THERAPEUTIC.map((key) => (
              <CheckRow
                key={key}
                label={t(`filter.th_${key}`)}
                count={count('therapeutic', (p) => p.therapeutic === key)}
                checked={filters.therapeutic.has(key)}
                onToggle={() =>
                  onChange({ ...filters, therapeutic: toggleSet(filters.therapeutic, key) })
                }
              />
            ))}
          </Section>

          <Section title={t('filter.price')}>
            <PriceRange
              min={filters.priceMin}
              max={filters.priceMax}
              onChange={(priceMin, priceMax) => onChange({ ...filters, priceMin, priceMax })}
            />
          </Section>

          <Section title={t('filter.maker')}>
            {MAKERS.map((maker) => (
              <CheckRow
                key={maker}
                label={maker}
                count={count('maker', (p) => p.maker === maker)}
                checked={filters.maker.has(maker)}
                onToggle={() => onChange({ ...filters, maker: toggleSet(filters.maker, maker) })}
              />
            ))}
          </Section>

          <Section title={t('filter.form')} defaultOpen={false}>
            {FORMS.map((key) => (
              <CheckRow
                key={key}
                label={t(`filter.f_${key}`)}
                count={count('form', (p) => p.form === key)}
                checked={filters.form.has(key)}
                onToggle={() => onChange({ ...filters, form: toggleSet(filters.form, key) })}
              />
            ))}
          </Section>

          <Section title={t('filter.properties')}>
            {(
              [
                ['generic', (p: CatalogueProduct) => p.generic],
                ['reimbursable', (p: CatalogueProduct) => p.reimbursable],
                ['coldChain', (p: CatalogueProduct) => p.coldChain],
                ['promo', (p: CatalogueProduct) => Boolean(p.promo)],
              ] as const
            ).map(([key, predicate]) => (
              <CheckRow
                key={key}
                label={t(
                  `filter.pr_${key === 'coldChain' ? 'cold' : key === 'promo' ? 'promo' : key}`,
                )}
                count={count(key, predicate)}
                checked={filters[key]}
                onToggle={() => onChange({ ...filters, [key]: !filters[key] })}
              />
            ))}
          </Section>

          <Section title={t('filter.availability')} defaultOpen={false}>
            {(['in', 'low'] as const).map((key) => (
              <CheckRow
                key={key}
                label={t(`filter.av_${key}`)}
                count={count('availability', (p) => p.stock === key)}
                checked={filters.availability.has(key)}
                onToggle={() =>
                  onChange({ ...filters, availability: toggleSet(filters.availability, key) })
                }
              />
            ))}
          </Section>
        </div>

        <footer className="flex items-center gap-3 border-t border-ink-100 px-5 py-3">
          <button
            type="button"
            onClick={() => onChange(emptyFilters())}
            className="text-sm font-medium text-ink-600 underline"
          >
            {t('filter.clear')}
          </button>
          <button
            type="button"
            onClick={onClose}
            disabled={results === 0}
            className="flex-1 rounded-xl bg-navy-900 py-3 text-sm font-semibold text-white disabled:bg-ink-300"
          >
            {results === 0 ? t('filter.no_results') : t('filter.show_results', { count: results })}
          </button>
        </footer>
      </aside>
    </div>
  );
}
