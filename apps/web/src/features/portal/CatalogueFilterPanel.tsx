import { useTranslation } from 'react-i18next';
import { Check, Snowflake, X } from 'lucide-react';

import { cn } from '../../lib/cn';
import { Button } from '../../components/ui/primitives';
import { qty } from '../../lib/format';
import {
  type CatalogueFacets,
  type CatalogueFilters,
  NO_FILTERS,
  countActive,
} from './catalogue-filters';

/**
 * The filter panel, built from what the depot actually stocks.
 *
 * Every option carries the number of products behind it, counted by the
 * server over the whole catalogue rather than over the page on screen. An
 * option with nothing behind it is not offered at all: a list where half
 * the choices return nothing teaches people to stop opening the panel.
 */

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-ink-100 px-5 py-4 first:border-t-0">
      <h3 className="mb-2.5 text-xs font-semibold text-ink-900">{title}</h3>
      {children}
    </section>
  );
}

/** One choice at a time: these are columns, not tags. */
function Choice({
  label,
  count,
  selected,
  onToggle,
}: {
  label: string;
  count: number;
  selected: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-pressed={selected}
      className={cn(
        'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-start transition-colors',
        selected ? 'bg-brand-50 ring-1 ring-brand-200' : 'hover:bg-ink-50',
      )}
    >
      <span
        className={cn(
          'grid size-4 shrink-0 place-items-center rounded border',
          selected ? 'border-brand-600 bg-brand-600' : 'border-ink-300',
        )}
        aria-hidden
      >
        {selected ? <Check className="size-3 text-white" /> : null}
      </span>
      <span dir="auto" className="min-w-0 flex-1 truncate text-sm text-ink-800">
        {label}
      </span>
      <span className="shrink-0 text-xs text-ink-400 tabular-nums">
        <bdi>{qty(count)}</bdi>
      </span>
    </button>
  );
}

export function CatalogueFilterPanel({
  open,
  filters,
  facets,
  resultCount,
  onChange,
  onClose,
}: {
  open: boolean;
  filters: CatalogueFilters;
  facets: CatalogueFacets;
  /** What the current filters actually return, straight from the server. */
  resultCount: number;
  onChange: (next: CatalogueFilters) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  if (!open) return null;

  const active = countActive(filters);
  const toggle = <K extends keyof CatalogueFilters>(key: K, value: CatalogueFilters[K]) =>
    onChange({ ...filters, [key]: filters[key] === value ? NO_FILTERS[key] : value });

  const entries = (counts: Record<string, number>) =>
    Object.entries(counts).sort(([a], [b]) => a.localeCompare(b));

  return (
    <div className="fixed inset-0 z-50 flex">
      <button
        type="button"
        aria-label={t('common.close')}
        onClick={onClose}
        className="flex-1 bg-navy-950/45"
      />
      <aside className="flex w-full max-w-sm flex-col bg-white shadow-(--shadow-raise)">
        <header className="flex items-center justify-between border-b border-ink-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-ink-900">{t('filter.title')}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('common.close')}
            className="grid size-8 place-items-center rounded-lg text-ink-400 hover:bg-ink-50"
          >
            <X className="size-4" aria-hidden />
          </button>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <Group title={t('filter.availability')}>
            <Choice
              label={t('filter.in_stock')}
              count={facets.inStock}
              selected={filters.inStockOnly}
              onToggle={() => onChange({ ...filters, inStockOnly: !filters.inStockOnly })}
            />
            {facets.coldChain > 0 ? (
              <Choice
                label={t('filter.cold_chain')}
                count={facets.coldChain}
                selected={filters.coldChain}
                onToggle={() => onChange({ ...filters, coldChain: !filters.coldChain })}
              />
            ) : null}
          </Group>

          {entries(facets.dosageForms).length > 0 ? (
            <Group title={t('filter.form')}>
              {entries(facets.dosageForms).map(([form, count]) => (
                <Choice
                  key={form}
                  label={t(`filter.form_${form}`, { defaultValue: form })}
                  count={count}
                  selected={filters.dosageForm === form}
                  onToggle={() => toggle('dosageForm', form)}
                />
              ))}
            </Group>
          ) : null}

          {entries(facets.manufacturers).length > 0 ? (
            <Group title={t('filter.maker')}>
              {entries(facets.manufacturers).map(([maker, count]) => (
                <Choice
                  key={maker}
                  label={maker}
                  count={count}
                  selected={filters.manufacturer === maker}
                  onToggle={() => toggle('manufacturer', maker)}
                />
              ))}
            </Group>
          ) : null}

          {entries(facets.categories).length > 1 ? (
            <Group title={t('filter.category')}>
              {entries(facets.categories).map(([category, count]) => (
                <Choice
                  key={category}
                  label={t(`filter.cat_${category}`, { defaultValue: category })}
                  count={count}
                  selected={filters.category === category}
                  onToggle={() => toggle('category', category)}
                />
              ))}
            </Group>
          ) : null}
        </div>

        <footer className="flex items-center gap-3 border-t border-ink-100 px-5 py-3">
          <Button
            variant="ghost"
            size="sm"
            disabled={active === 0}
            onClick={() => onChange(NO_FILTERS)}
          >
            {t('filter.clear')}
          </Button>
          <Button variant="primary" size="md" className="ms-auto flex-1" onClick={onClose}>
            <bdi>{t('filter.show', { count: resultCount })}</bdi>
          </Button>
        </footer>
      </aside>
    </div>
  );
}

/** A cold-chain line is worth marking wherever it appears. */
export function ColdChainMark() {
  return <Snowflake className="size-3.5 shrink-0 text-brand-500" aria-hidden />;
}
