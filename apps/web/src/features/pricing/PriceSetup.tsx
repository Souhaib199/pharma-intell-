import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search, Trash2 } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, pct } from '../../lib/format';
import { api } from '../../lib/api/client';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import type { Page } from '../admin/admin-data';
import { signInErrorMessage } from '../auth/errors';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { useSearchState } from '../parties/PartyList';
import { searchTerm } from '../parties/party-data';
import {
  type ApiPricingPolicy,
  type ApiProductPricing,
  type PolicyDraft,
  amountInvalid,
  draftProblem,
  policyBody,
  policyDraft,
  productBody,
  sameDraft,
} from './price-list-data';

const POLICY_KEY = ['pricing-policy'];
const BASIS_LABEL = {
  '': 'pricing.basis_unset',
  cost_markup: 'pricing.basis_markup',
  sale_margin: 'pricing.basis_margin',
} as const;

function RulesForm({ policy, manage }: { policy: ApiPricingPolicy; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<PolicyDraft>(() => policyDraft(policy));
  const [failure, setFailure] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const problem = draftProblem(draft);
  const ready = problem === null && !sameDraft(draft, policyDraft(policy));
  const set = (change: Partial<PolicyDraft>) => {
    setSaved(false);
    setDraft({ ...draft, ...change });
  };
  const setBand = (index: number, change: Partial<PolicyDraft['bands'][number]>) =>
    set({ bands: draft.bands.map((band, i) => (i === index ? { ...band, ...change } : band)) });

  const save = useMutation({
    mutationFn: () => api.put<ApiPricingPolicy>('/api/v1/pricing/policy', policyBody(draft)),
    onSuccess: async (next) => {
      setFailure(null);
      setSaved(true);
      setDraft(policyDraft(next));
      queryClient.setQueryData(POLICY_KEY, next);
      await queryClient.invalidateQueries({ queryKey: ['pricing-products'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('pricing.rules_title')} hint={t('pricing.rules_hint')} />
      <form
        className="space-y-4 p-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) save.mutate();
        }}
      >
        <fieldset>
          <legend className="text-xs font-medium text-ink-700">{t('pricing.rules_basis')}</legend>
          <div className="mt-1.5 grid gap-2 sm:grid-cols-3">
            {(['', 'cost_markup', 'sale_margin'] as const).map((value) => (
              <label
                key={value || 'none'}
                className={cn(
                  'flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm ring-1',
                  draft.basis === value ? 'bg-brand-50 ring-brand-500' : 'ring-ink-200',
                )}
              >
                <input
                  type="radio"
                  name="basis"
                  value={value}
                  disabled={!manage}
                  checked={draft.basis === value}
                  onChange={() => set({ basis: value })}
                />
                {t(BASIS_LABEL[value])}
              </label>
            ))}
          </div>
          <p className="mt-1.5 text-xs text-ink-500">{t('pricing.rules_basis_hint')}</p>
        </fieldset>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('pricing.rules_local_rate')}>
            <Input
              dir="ltr"
              inputMode="decimal"
              className="tabular-nums"
              disabled={!manage}
              placeholder="—"
              value={draft.localRate}
              onChange={(e) => set({ localRate: e.target.value })}
            />
          </Field>
          <Field label={t('pricing.rules_imported_rate')}>
            <Input
              dir="ltr"
              inputMode="decimal"
              className="tabular-nums"
              disabled={!manage}
              placeholder="—"
              value={draft.importedRate}
              onChange={(e) => set({ importedRate: e.target.value })}
            />
          </Field>
        </div>

        <fieldset>
          <legend className="text-xs font-medium text-ink-700">{t('pricing.rules_bands')}</legend>
          <p className="mt-0.5 text-xs text-ink-500">{t('pricing.rules_bands_hint')}</p>
          {draft.bands.length === 0 ? (
            <p className="mt-2 text-sm text-ink-500">{t('pricing.rules_no_bands')}</p>
          ) : (
            <ol className="mt-2 space-y-2">
              {draft.bands.map((band, index) => (
                <li key={index} className="flex items-end gap-2">
                  <Field label={t('pricing.band_up_to')}>
                    <Input
                      dir="ltr"
                      inputMode="decimal"
                      className="tabular-nums"
                      disabled={!manage}
                      placeholder={t('pricing.band_open')}
                      value={band.upTo}
                      onChange={(e) => setBand(index, { upTo: e.target.value })}
                    />
                  </Field>
                  <Field label={t('pricing.band_rate')}>
                    <Input
                      dir="ltr"
                      inputMode="decimal"
                      className="tabular-nums"
                      disabled={!manage}
                      value={band.rate}
                      onChange={(e) => setBand(index, { rate: e.target.value })}
                    />
                  </Field>
                  {manage ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label={t('pricing.band_remove')}
                      onClick={() => set({ bands: draft.bands.filter((_, i) => i !== index) })}
                    >
                      <Trash2 className="size-3.5" aria-hidden />
                    </Button>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
          {manage && draft.bands.length < 10 ? (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              className="mt-2"
              onClick={() => set({ bands: [...draft.bands, { upTo: '', rate: '' }] })}
            >
              <Plus className="size-3.5" aria-hidden />
              {t('pricing.band_add')}
            </Button>
          ) : null}
        </fieldset>

        {problem ? (
          <p role="alert" className="text-xs text-danger-700">
            {t(`pricing.problem_${problem}`)}
          </p>
        ) : null}
        {manage ? (
          <div className="flex items-center gap-3">
            <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
              {t('common.save')}
            </Button>
            {failure ? (
              <p role="alert" dir="auto" className="text-xs text-danger-700">
                {failure}
              </p>
            ) : saved ? (
              <p role="status" className="text-xs text-accent-700">
                {t('admin.saved')}
              </p>
            ) : null}
          </div>
        ) : null}
      </form>
    </Card>
  );
}

function ProductEditor({ row, onDone }: { row: ApiProductPricing; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [price, setPrice] = useState(row.price ? String(Number(row.price.unit_price)) : '');
  const [typedCost, setTypedCost] = useState(
    row.typed_cost === null ? '' : String(Number(row.typed_cost)),
  );
  const [failure, setFailure] = useState<string | null>(null);
  const bad = amountInvalid(price) || amountInvalid(typedCost);
  const body = bad ? null : productBody(row, price, typedCost);

  const save = useMutation({
    mutationFn: () =>
      api.put<ApiProductPricing>(`/api/v1/pricing/products/${row.product_id}`, body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['pricing-products'] });
      onDone();
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <form
      className="mt-3 grid gap-3 rounded-lg bg-ink-50 p-3 sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (body) save.mutate();
      }}
    >
      <Field label={t('pricing.selling_price')}>
        <Input
          dir="ltr"
          inputMode="decimal"
          className="tabular-nums"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
      </Field>
      <Field label={t('pricing.typed_cost')}>
        <Input
          aria-describedby={`typed-cost-${row.product_id}`}
          dir="ltr"
          inputMode="decimal"
          className="tabular-nums"
          value={typedCost}
          onChange={(e) => setTypedCost(e.target.value)}
        />
        <span id={`typed-cost-${row.product_id}`} className="mt-1 block text-xs text-ink-500">
          {t('pricing.typed_cost_hint')}
        </span>
      </Field>
      {bad ? (
        <p role="alert" className="text-xs text-danger-700 sm:col-span-2">
          {t('pricing.amount_wrong')}
        </p>
      ) : null}
      {failure ? (
        <p role="alert" dir="auto" className="text-xs text-danger-700 sm:col-span-2">
          {failure}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <Button type="submit" size="sm" loading={save.isPending} disabled={!body}>
          {t('common.save')}
        </Button>
        {row.suggested_price ? (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => setPrice(String(Number(row.suggested_price)))}
          >
            {t('pricing.use_suggested')}
          </Button>
        ) : null}
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          {t('common.cancel')}
        </Button>
      </div>
    </form>
  );
}

function ProductRow({ row, manage }: { row: ApiProductPricing; manage: boolean }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const currency = row.currency_code;
  return (
    <div className="px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-ink-900" dir="auto">
            {row.product_name}
          </p>
          <p className="text-xs text-ink-500" dir="ltr">
            {row.product_code}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          <Badge tone="neutral">{t(`products.category_${row.category}`)}</Badge>
          {row.origin ? <Badge tone="neutral">{t(`pricing.${row.origin}`)}</Badge> : null}
          {row.over_ceiling ? <Badge tone="danger">{t('pricing.over_ceiling')}</Badge> : null}
        </div>
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">
        <div>
          <dt className="text-ink-500">{t('pricing.cost')}</dt>
          <dd className="tabular-nums text-ink-900">
            {money(row.cost, currency)}
            {row.cost_source ? (
              <span className="block text-ink-400">{t(`pricing.cost_${row.cost_source}`)}</span>
            ) : null}
          </dd>
        </div>
        <div>
          <dt className="text-ink-500">{t('pricing.current_price')}</dt>
          <dd className="tabular-nums text-ink-900">
            {row.price ? money(row.price.unit_price, currency) : t('pricing.no_price')}
          </dd>
        </div>
        <div>
          <dt className="text-ink-500">{t('pricing.suggested')}</dt>
          <dd className="tabular-nums text-ink-900">
            {row.suggested_price ? (
              money(row.suggested_price, currency)
            ) : (
              <span className="text-ink-500">
                {t(`pricing.why_${row.no_suggestion_because ?? 'basis'}`)}
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt className="text-ink-500">{t('pricing.ceiling')}</dt>
          <dd
            className={cn(
              'tabular-nums',
              row.over_ceiling ? 'font-medium text-danger-700' : 'text-ink-900',
            )}
          >
            {row.ceiling_price
              ? `${money(row.ceiling_price, currency)} (${pct(Number(row.ceiling_rate))})`
              : row.regulated
                ? '—'
                : t('pricing.not_regulated')}
          </dd>
        </div>
      </dl>
      {editing ? (
        <ProductEditor row={row} onDone={() => setEditing(false)} />
      ) : manage ? (
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="mt-2"
          onClick={() => setEditing(true)}
        >
          {t('pricing.edit_price')}
        </Button>
      ) : null}
    </div>
  );
}

function PriceList({ manage }: { manage: boolean }) {
  const { t } = useTranslation();
  const search = useSearchState();
  const query = useQuery({
    queryKey: ['pricing-products', search.term, search.page],
    queryFn: () =>
      api.getAt<Page<ApiProductPricing>>('/api/v1/pricing/products', {
        page: search.page,
        page_size: search.pageSize,
        search: search.term || undefined,
      }),
  });
  const pages = query.data ? Math.max(1, Math.ceil(query.data.total / search.pageSize)) : 1;

  return (
    <Card>
      <CardHeader title={t('pricing.list_title')} hint={t('pricing.list_hint')} />
      <PriceSearch search={search} />
      {query.isPending ? (
        <LoadingBlock label={t('common.loading')} />
      ) : query.isError ? (
        <ErrorState
          title={t('common.error_title')}
          message={signInErrorMessage(query.error, t)}
          onRetry={() => void query.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : query.data.items.length === 0 ? (
        <EmptyState title={search.term ? t('parties.none_match') : t('pricing.list_empty')} />
      ) : (
        <>
          <ul className="divide-y divide-ink-100">
            {query.data.items.map((row) => (
              <li key={row.product_id}>
                <ProductRow row={row} manage={manage} />
              </li>
            ))}
          </ul>
          {pages > 1 ? (
            <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2 text-xs text-ink-600">
              <Button
                size="sm"
                variant="ghost"
                type="button"
                disabled={search.page <= 1}
                onClick={() => search.setPage(search.page - 1)}
              >
                {t('products.previous')}
              </Button>
              <span>{t('products.page_of', { page: search.page, pages })}</span>
              <Button
                size="sm"
                variant="ghost"
                type="button"
                disabled={search.page >= pages}
                onClick={() => search.setPage(search.page + 1)}
              >
                {t('products.next')}
              </Button>
            </div>
          ) : null}
        </>
      )}
    </Card>
  );
}

function PriceSearch({ search }: { search: ReturnType<typeof useSearchState> }) {
  const { t } = useTranslation();
  const [text, setText] = useState(search.term);
  return (
    <form
      role="search"
      className="flex gap-2 border-b border-ink-100 p-4"
      onSubmit={(event) => {
        event.preventDefault();
        const term = searchTerm(text);
        setText(term);
        search.setTerm(term);
      }}
    >
      <Input
        type="search"
        dir="auto"
        className="min-w-0 flex-1"
        aria-label={t('pricing.search')}
        placeholder={t('pricing.search')}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          if (event.target.value === '') search.setTerm('');
        }}
      />
      <Button type="submit" size="sm" variant="secondary" aria-label={t('parties.search_go')}>
        <Search className="size-3.5" aria-hidden />
      </Button>
    </form>
  );
}

/** Rules first, then every product priced by them. */
export function PriceSetup() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'pricing.manage');
  const policy = useQuery({
    queryKey: POLICY_KEY,
    queryFn: () => api.getAt<ApiPricingPolicy>('/api/v1/pricing/policy'),
  });
  if (policy.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (policy.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={signInErrorMessage(policy.error, t)}
        onRetry={() => void policy.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  return (
    <div className="space-y-4">
      {policy.data.missing.length > 0 ? (
        <p
          role="status"
          className="rounded-(--radius-card) bg-warn-100 px-4 py-3 text-xs text-warn-700"
        >
          {t('pricing.rules_missing')}
        </p>
      ) : null}
      <RulesForm key={JSON.stringify(policy.data)} policy={policy.data} manage={manage} />
      <PriceList manage={manage} />
    </div>
  );
}
