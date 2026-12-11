import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { FileUp, Plus, Search } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { qty } from '../../lib/format';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { type Page, adminErrorMessage } from '../admin/admin-data';
import { ProductFields, SELECT, useManufacturers } from './ProductForm';
import {
  type ApiProduct,
  CATEGORIES,
  EMPTY_PRODUCT,
  PRODUCT_STATUSES,
  type ProductDraft,
  STORAGE_CLASSES,
  draftProblem,
  productCreateBody,
  productLine,
  searchTerm,
} from './product-data';

const PAGE_SIZE = 25;

type Filters = {
  search: string;
  category: string;
  storage: string;
  status: string;
  manufacturer: string;
};

const NO_FILTERS: Filters = { search: '', category: '', storage: '', status: '', manufacturer: '' };

function AddProduct({ onCancel }: { onCancel: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<ProductDraft>(EMPTY_PRODUCT);
  const [failure, setFailure] = useState<string | null>(null);
  const body = productCreateBody(draft);
  const problem = draftProblem(draft, true);

  const add = useMutation({
    mutationFn: () => api.post<ApiProduct>('/api/v1/products', body),
    onSuccess: async (product) => {
      await queryClient.invalidateQueries({ queryKey: ['products'] });
      void navigate(`/products/${product.id}`);
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('products.add')} hint={t('products.add_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) add.mutate();
        }}
      >
        <ProductFields
          draft={draft}
          set={(change) => setDraft({ ...draft, ...change })}
          mode="add"
          withShelfDays={false}
        />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
            <Plus className="size-3.5" aria-hidden />
            {t('products.add')}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
          {problem && draft.code + draft.name !== '' ? (
            <p className="text-xs text-ink-500">{t(problem)}</p>
          ) : null}
          {failure ? (
            <p role="alert" dir="auto" className="basis-full text-xs text-danger-700">
              {failure}
            </p>
          ) : null}
        </div>
      </form>
    </Card>
  );
}

function FilterBar({ filters, set }: { filters: Filters; set: (f: Filters) => void }) {
  const { t } = useTranslation();
  const manufacturers = useManufacturers();
  const [text, setText] = useState(filters.search);
  const makers = [...(manufacturers.data?.items ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );
  const select = (key: keyof Filters, label: string, options: [string, string][]) => (
    <select
      aria-label={label}
      className={cn(SELECT, 'sm:w-auto')}
      value={filters[key]}
      onChange={(e) => set({ ...filters, [key]: e.target.value })}
    >
      <option value="">{label}</option>
      {options.map(([value, text]) => (
        <option key={value} value={value}>
          {text}
        </option>
      ))}
    </select>
  );

  return (
    <div className="flex flex-col gap-2 border-b border-ink-100 p-4 sm:flex-row sm:flex-wrap">
      <form
        className="flex min-w-0 flex-1 gap-2"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const term = searchTerm(text);
          setText(term);
          set({ ...filters, search: term });
        }}
      >
        <Input
          type="search"
          dir="auto"
          className="min-w-0 flex-1"
          aria-label={t('products.search')}
          placeholder={t('products.search')}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            if (e.target.value === '') set({ ...filters, search: '' });
          }}
        />
        <Button type="submit" size="sm" variant="secondary" aria-label={t('products.search_go')}>
          <Search className="size-3.5" aria-hidden />
        </Button>
      </form>
      {select(
        'category',
        t('products.category_all'),
        CATEGORIES.map((value) => [value, t(`products.category_${value}`)]),
      )}
      {select(
        'storage',
        t('products.storage_all'),
        STORAGE_CLASSES.map((value) => [value, t(`products.storage_${value}`)]),
      )}
      {select(
        'status',
        t('products.status_all'),
        PRODUCT_STATUSES.map((value) => [value, t(`products.status_${value}`)]),
      )}
      {makers.length > 0
        ? select(
            'manufacturer',
            t('products.manufacturer_all'),
            makers.map((maker) => [maker.id, maker.name]),
          )
        : null}
    </div>
  );
}

export function ProductsPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'products.manage');
  const [adding, setAdding] = useState(false);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);

  const products = useQuery({
    queryKey: ['products', filters, page],
    queryFn: () =>
      api.getAt<Page<ApiProduct>>('/api/v1/products', {
        page,
        page_size: PAGE_SIZE,
        search: filters.search,
        category: filters.category,
        storage_class: filters.storage,
        status: filters.status,
        manufacturer_id: filters.manufacturer,
      }),
    placeholderData: keepPreviousData,
  });
  const total = products.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const filtered = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);

  return (
    <div className="space-y-4">
      {manage ? (
        adding ? (
          <AddProduct onCancel={() => setAdding(false)} />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setAdding(true)}>
              <Plus className="size-3.5" aria-hidden />
              {t('products.add')}
            </Button>
            <Link
              to="/imports"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-medium text-brand-700 ring-1 ring-ink-200 hover:bg-ink-50"
            >
              <FileUp className="size-3.5" aria-hidden />
              {t('products.import')}
            </Link>
          </div>
        )
      ) : null}
      <Card className="overflow-hidden">
        <CardHeader title={t('products.list_title')} hint={t('products.count', { count: total })} />
        <FilterBar
          filters={filters}
          set={(next) => {
            setFilters(next);
            setPage(1);
          }}
        />
        {products.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : products.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={adminErrorMessage(products.error, t)}
            onRetry={() => void products.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : products.data.items.length === 0 ? (
          <EmptyState
            title={filtered ? t('products.none_match') : t('products.none')}
            hint={!filtered && manage ? t('products.none_hint') : undefined}
          />
        ) : (
          <ul className="divide-y divide-ink-100">
            {products.data.items.map((product) => {
              const line = productLine(
                product,
                product.dosage_form ? t(`filter.form_${product.dosage_form}`) : null,
              );
              return (
                <li key={product.id}>
                  <Link
                    to={`/products/${product.id}`}
                    className={cn(
                      'flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 text-xs hover:bg-ink-50',
                      product.status !== 'active' && 'text-ink-500',
                    )}
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-ink-500" dir="ltr">
                          {product.product_code}
                        </span>
                        <span className="font-medium text-ink-900" dir="auto">
                          {product.commercial_name}
                        </span>
                        {product.status !== 'active' ? (
                          <Badge>{t(`products.status_${product.status}`)}</Badge>
                        ) : null}
                      </p>
                      <p className="text-ink-600" dir="auto">
                        {[line, product.manufacturer_name].filter(Boolean).join(' · ') ||
                          product.generic_name ||
                          '—'}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {product.storage_class !== 'ambient' ? (
                        <Badge tone={product.storage_class === 'controlled' ? 'warn' : 'brand'}>
                          {t(`products.storage_${product.storage_class}`)}
                        </Badge>
                      ) : null}
                      <span
                        className={cn(
                          'tabular-nums',
                          (product.stock_units ?? 0) === 0 ? 'text-ink-400' : 'text-ink-900',
                        )}
                      >
                        {(product.stock_units ?? 0) === 0
                          ? t('products.no_stock')
                          : t('products.units', {
                              count: product.stock_units ?? 0,
                              n: qty(product.stock_units),
                            })}
                      </span>
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
        {pages > 1 ? (
          <div className="flex items-center justify-between border-t border-ink-100 px-4 py-2 text-xs text-ink-600">
            <Button
              size="sm"
              variant="ghost"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              {t('products.previous')}
            </Button>
            <span>{t('products.page_of', { page, pages })}</span>
            <Button
              size="sm"
              variant="ghost"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              {t('products.next')}
            </Button>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
