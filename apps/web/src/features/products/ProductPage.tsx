import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Star } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { isoDate, qty } from '../../lib/format';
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
  type Tone,
} from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { type Page, adminErrorMessage } from '../admin/admin-data';
import type { ApiSupplier } from '../parties/party-data';
import { ProductFields, SELECT } from './ProductForm';
import {
  type ApiProduct,
  type ApiProductSupplier,
  type ApiStockRow,
  type LotStock,
  type ProductDraft,
  draftProblem,
  productDraft,
  productLine,
  productPatch,
  shelfDaysChange,
  stockByDepot,
} from './product-data';

const QUALITY_TONE: Record<LotStock['quality'], Tone> = {
  released: 'success',
  under_review: 'brand',
  quarantined: 'warn',
  rejected: 'danger',
};

function EditProduct({
  product,
  withShelfDays,
  onDone,
}: {
  product: ApiProduct;
  withShelfDays: boolean;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<ProductDraft>(productDraft(product));
  const [failure, setFailure] = useState<string | null>(null);
  const patch = productPatch(product, draft);
  const shelf = withShelfDays ? shelfDaysChange(product, draft) : undefined;
  const problem = draftProblem(draft, false);

  const save = useMutation({
    mutationFn: async () => {
      if (patch) await api.patch<ApiProduct>(`/api/v1/products/${product.id}`, patch);
      // Shelf time belongs to stock, not to the catalogue, and has its own
      // permission and route on the server.
      if (shelf !== undefined) {
        await api.put(`/api/v1/inventory/near-expiry/products/${product.id}/shelf-days`, {
          pharmacy_shelf_days: shelf,
        });
      }
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['product', product.id] });
      await queryClient.invalidateQueries({ queryKey: ['products'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  const changed = patch !== null || shelf !== undefined;

  return (
    <Card>
      <CardHeader title={t('products.edit_title')} hint={t('products.edit_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (changed && !problem) save.mutate();
        }}
      >
        <ProductFields
          draft={draft}
          set={(change) => setDraft({ ...draft, ...change })}
          mode="edit"
          withShelfDays={withShelfDays}
        />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button
            type="submit"
            size="sm"
            loading={save.isPending}
            disabled={!changed || problem !== null}
          >
            {t('common.save')}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={onDone}>
            {t('common.cancel')}
          </Button>
          {draft.status === 'discontinued' && product.status !== 'discontinued' ? (
            <p className="text-xs text-warn-700">{t('products.discontinue_hint')}</p>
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

function Fact({ label, value, ltr }: { label: string; value: string | null; ltr?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-ink-500">{label}</dt>
      <dd className="truncate text-ink-900" dir={ltr ? 'ltr' : 'auto'}>
        {value || '—'}
      </dd>
    </div>
  );
}

function Details({ product }: { product: ApiProduct }) {
  const { t } = useTranslation();
  return (
    <Card>
      <CardHeader title={t('products.details')} />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4 text-xs sm:grid-cols-3 lg:grid-cols-4">
        <Fact label={t('products.generic')} value={product.generic_name} />
        <Fact label={t('products.category')} value={t(`products.category_${product.category}`)} />
        <Fact label={t('products.strength')} value={product.strength} />
        <Fact
          label={t('products.form')}
          value={product.dosage_form ? t(`filter.form_${product.dosage_form}`) : null}
        />
        <Fact label={t('products.presentation')} value={product.presentation} />
        <Fact label={t('products.manufacturer')} value={product.manufacturer_name ?? null} />
        <Fact label={t('products.country')} value={product.country_of_manufacture} ltr />
        <Fact label={t('products.gtin')} value={product.barcode_gtin} ltr />
        <Fact label={t('products.registration')} value={product.registration_reference} ltr />
        <Fact
          label={t('products.storage')}
          value={t(`products.storage_${product.storage_class}`)}
        />
        <Fact
          label={t('products.shelf_days')}
          value={
            product.pharmacy_shelf_days == null
              ? t('products.shelf_days_default')
              : t('products.days', { count: product.pharmacy_shelf_days })
          }
        />
      </dl>
    </Card>
  );
}

function Stock({ productId }: { productId: string }) {
  const { t } = useTranslation();
  const stock = useQuery({
    queryKey: ['product-stock', productId],
    queryFn: () =>
      api.getAt<Page<ApiStockRow>>('/api/v1/inventory', {
        product_id: productId,
        page: 1,
        page_size: 100,
      }),
  });
  const depots = stockByDepot(stock.data?.items ?? []);

  return (
    <Card className="overflow-hidden">
      <CardHeader title={t('products.stock_title')} hint={t('products.stock_hint')} />
      {stock.isPending ? (
        <LoadingBlock label={t('common.loading')} />
      ) : stock.isError ? (
        <ErrorState
          title={t('common.error_title')}
          message={adminErrorMessage(stock.error, t)}
          onRetry={() => void stock.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : depots.length === 0 ? (
        <EmptyState title={t('products.no_stock')} />
      ) : (
        <ul className="divide-y divide-ink-100">
          {depots.map((depot) => (
            <li key={depot.warehouseId} className="space-y-2 px-4 py-3 text-xs">
              <p className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span className="font-mono text-ink-500" dir="ltr">
                    {depot.code}
                  </span>
                  <span className="font-medium text-ink-900" dir="auto">
                    {depot.name}
                  </span>
                </span>
                <span className="tabular-nums text-ink-900">
                  {t('products.units', { count: depot.quantity, n: qty(depot.quantity) })}
                  <span className="text-ink-500">
                    {' · '}
                    {t('products.available', { n: qty(depot.available) })}
                  </span>
                </span>
              </p>
              <ul className="divide-y divide-ink-100 rounded-lg ring-1 ring-ink-100">
                {depot.lots.map((lot) => (
                  <li
                    key={lot.batchId}
                    className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                  >
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-ink-900" dir="ltr">
                        {lot.batchNumber}
                      </span>
                      <span
                        className={cn(
                          'tabular-nums',
                          lot.expiryDays < 0
                            ? 'text-danger-700'
                            : lot.expiryDays <= 90
                              ? 'text-warn-700'
                              : 'text-ink-600',
                        )}
                        dir="ltr"
                      >
                        {t('products.expires', { date: isoDate(lot.expiryDate) })}
                      </span>
                      <Badge tone={QUALITY_TONE[lot.quality]}>{t(`status.${lot.quality}`)}</Badge>
                    </span>
                    <span className="tabular-nums text-ink-900">{qty(lot.quantity)}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function LinkSupplier({
  productId,
  linked,
  onDone,
}: {
  productId: string;
  linked: string[];
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [supplierId, setSupplierId] = useState('');
  const [code, setCode] = useState('');
  const [preferred, setPreferred] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const suppliers = useQuery({
    queryKey: ['suppliers', 'active-all'],
    queryFn: () =>
      api.getAt<Page<ApiSupplier>>('/api/v1/suppliers', {
        page: 1,
        page_size: 100,
        status: 'active',
      }),
  });
  const choices = (suppliers.data?.items ?? []).filter((item) => !linked.includes(item.id));

  const link = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/products/${productId}/suppliers/${supplierId}`, {
        supplier_product_code: code.trim() || null,
        is_preferred: preferred,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['product-suppliers', productId] });
      await queryClient.invalidateQueries({ queryKey: ['suppliers'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  if (suppliers.isSuccess && choices.length === 0) {
    return (
      <p className="border-t border-ink-100 px-4 py-3 text-xs text-ink-500">
        {t('products.no_supplier_to_link')}{' '}
        <Link to="/suppliers" className="font-medium text-brand-700 hover:underline">
          {t('products.go_suppliers')}
        </Link>
      </p>
    );
  }
  return (
    <form
      className="grid gap-3 border-t border-ink-100 p-4 sm:grid-cols-3"
      autoComplete="off"
      onSubmit={(event) => {
        event.preventDefault();
        if (supplierId) link.mutate();
      }}
    >
      <Field label={t('products.supplier')} required>
        <select
          className={SELECT}
          value={supplierId}
          onChange={(event) => setSupplierId(event.target.value)}
        >
          <option value="">{t('products.pick_supplier')}</option>
          {choices.map((item) => (
            <option key={item.id} value={item.id}>
              {item.supplier_code} · {item.display_name || item.legal_name}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('products.their_code')}>
        <Input dir="ltr" maxLength={100} value={code} onChange={(e) => setCode(e.target.value)} />
      </Field>
      <label className="flex items-center gap-2 self-end pb-2 text-xs text-ink-700">
        <input
          type="checkbox"
          checked={preferred}
          onChange={(event) => setPreferred(event.target.checked)}
        />
        {t('products.make_preferred')}
      </label>
      <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
        <Button type="submit" size="sm" loading={link.isPending} disabled={!supplierId}>
          {t('products.link_supplier')}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          {t('common.cancel')}
        </Button>
        {failure ? (
          <p role="alert" dir="auto" className="basis-full text-xs text-danger-700">
            {failure}
          </p>
        ) : null}
      </div>
    </form>
  );
}

function Suppliers({ productId, manage }: { productId: string; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [linking, setLinking] = useState(false);
  const suppliers = useQuery({
    queryKey: ['product-suppliers', productId],
    queryFn: () => api.getAt<ApiProductSupplier[]>(`/api/v1/products/${productId}/suppliers`),
  });
  const unlink = useMutation({
    mutationFn: (supplierId: string) =>
      api.remove(`/api/v1/products/${productId}/suppliers/${supplierId}`),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['product-suppliers', productId] });
      await queryClient.invalidateQueries({ queryKey: ['suppliers'] });
    },
  });
  const items = [...(suppliers.data ?? [])].sort(
    (a, b) => Number(b.is_preferred) - Number(a.is_preferred),
  );

  return (
    <Card className="overflow-hidden">
      <CardHeader title={t('products.suppliers_title')} />
      {suppliers.isPending ? (
        <LoadingBlock label={t('common.loading')} />
      ) : suppliers.isError ? (
        <ErrorState
          title={t('common.error_title')}
          message={adminErrorMessage(suppliers.error, t)}
          onRetry={() => void suppliers.refetch()}
          retryLabel={t('common.retry')}
        />
      ) : items.length === 0 ? (
        <EmptyState title={t('products.no_suppliers')} />
      ) : (
        <ul className="divide-y divide-ink-100">
          {items.map((supplier) => (
            <li
              key={supplier.supplier_id}
              className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs"
            >
              <span className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/suppliers/${supplier.supplier_id}`}
                  className="font-mono text-ink-500 hover:underline"
                  dir="ltr"
                >
                  {supplier.supplier_code}
                </Link>
                <span className="font-medium text-ink-900" dir="auto">
                  {supplier.supplier_name}
                </span>
                {supplier.is_preferred ? (
                  <Badge tone="brand">
                    <Star className="size-3" aria-hidden />
                    {t('products.preferred')}
                  </Badge>
                ) : null}
              </span>
              <span className="flex flex-wrap items-center gap-2">
                {supplier.supplier_product_code ? (
                  <span className="text-ink-600">
                    {t('products.their_code')}{' '}
                    <span className="font-mono" dir="ltr">
                      {supplier.supplier_product_code}
                    </span>
                  </span>
                ) : null}
                {manage ? (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={unlink.isPending}
                    onClick={() => unlink.mutate(supplier.supplier_id)}
                  >
                    {t('products.unlink')}
                  </Button>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      )}
      {manage && suppliers.isSuccess ? (
        linking ? (
          <LinkSupplier
            productId={productId}
            linked={items.map((item) => item.supplier_id)}
            onDone={() => setLinking(false)}
          />
        ) : (
          <div className="border-t border-ink-100 px-4 py-3">
            <Button size="sm" variant="secondary" onClick={() => setLinking(true)}>
              {t('products.link_supplier')}
            </Button>
          </div>
        )
      ) : null}
    </Card>
  );
}

export function ProductPage() {
  const { t } = useTranslation();
  const { productId = '' } = useParams();
  const session = useSession();
  const manage = can(session, 'products.manage');
  const [editing, setEditing] = useState(false);

  const product = useQuery({
    queryKey: ['product', productId],
    queryFn: () => api.getAt<ApiProduct>(`/api/v1/products/${productId}`),
  });

  const back = (
    <Link
      to="/products"
      className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
    >
      <ArrowLeft className="size-3.5 rtl:rotate-180" aria-hidden />
      {t('products.back')}
    </Link>
  );

  if (product.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (product.isError) {
    return (
      <div className="space-y-4">
        {back}
        <ErrorState
          title={t('common.error_title')}
          message={adminErrorMessage(product.error, t)}
          onRetry={() => void product.refetch()}
          retryLabel={t('common.retry')}
        />
      </div>
    );
  }

  const item = product.data;
  const line = productLine(item, item.dosage_form ? t(`filter.form_${item.dosage_form}`) : null);

  return (
    <div className="space-y-4">
      {back}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3 p-4">
          <div className="min-w-0 space-y-1">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-ink-500" dir="ltr">
                {item.product_code}
              </span>
              <Badge tone={item.status === 'active' ? 'success' : 'neutral'}>
                {t(`products.status_${item.status}`)}
              </Badge>
              {item.storage_class !== 'ambient' ? (
                <Badge tone={item.storage_class === 'controlled' ? 'warn' : 'brand'}>
                  {t(`products.storage_${item.storage_class}`)}
                </Badge>
              ) : null}
            </p>
            <h2 className="text-lg font-semibold text-ink-900" dir="auto">
              {item.commercial_name}
            </h2>
            {line ? (
              <p className="text-sm text-ink-600" dir="auto">
                {line}
              </p>
            ) : null}
            <p className="text-sm tabular-nums text-ink-900">
              {t('products.units', { count: item.stock_units ?? 0, n: qty(item.stock_units ?? 0) })}
              <span className="text-ink-500">
                {' · '}
                {t('products.available', { n: qty(item.available_units ?? 0) })}
              </span>
            </p>
          </div>
          {manage && !editing ? (
            <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
              {t('admin.edit')}
            </Button>
          ) : null}
        </div>
      </Card>
      {editing ? (
        <EditProduct
          product={item}
          withShelfDays={can(session, 'inventory.manage')}
          onDone={() => setEditing(false)}
        />
      ) : (
        <Details product={item} />
      )}
      {can(session, 'inventory.read') ? <Stock productId={item.id} /> : null}
      {/* Linking needs the supplier list as well as the right to change the product. */}
      <Suppliers
        productId={item.id}
        manage={can(session, 'products.manage') && can(session, 'suppliers.read')}
      />
    </div>
  );
}
