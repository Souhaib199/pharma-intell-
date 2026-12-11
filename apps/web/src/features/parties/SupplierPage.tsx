import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';

import { api } from '../../lib/api/client';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingBlock,
} from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { adminErrorMessage } from '../admin/admin-data';
import type { ApiProduct } from '../products/product-data';
import { FactList, PartyFields, StatusField } from './PartyForm';
import {
  type ApiSupplier,
  type Draft,
  SUPPLIER_FIELDS,
  draftOf,
  draftProblem,
  patchBody,
} from './party-data';

function EditSupplier({ supplier, onDone }: { supplier: ApiSupplier; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const record = supplier as unknown as Record<string, unknown>;
  const [draft, setDraft] = useState<Draft>(draftOf(record, SUPPLIER_FIELDS));
  const [failure, setFailure] = useState<string | null>(null);
  const patch = patchBody(record, draft, SUPPLIER_FIELDS);
  const problem = draftProblem(draft, SUPPLIER_FIELDS, false);
  const set = (change: Draft) => setDraft({ ...draft, ...change });

  const save = useMutation({
    mutationFn: () => api.patch<ApiSupplier>(`/api/v1/suppliers/${supplier.id}`, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['supplier', supplier.id] });
      await queryClient.invalidateQueries({ queryKey: ['suppliers'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('parties.edit_supplier')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (patch) save.mutate();
        }}
      >
        <PartyFields fields={SUPPLIER_FIELDS} draft={draft} set={set} creating={false} />
        <StatusField
          value={draft.status ?? supplier.status}
          statuses={['active', 'inactive']}
          set={(status) => set({ status })}
        />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={save.isPending} disabled={!patch}>
            {t('common.save')}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={onDone}>
            {t('common.cancel')}
          </Button>
          {problem ? <p className="text-xs text-ink-500">{t(problem)}</p> : null}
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

function Products({ supplierId }: { supplierId: string }) {
  const { t } = useTranslation();
  const products = useQuery({
    queryKey: ['supplier-products', supplierId],
    queryFn: () => api.getAt<ApiProduct[]>(`/api/v1/suppliers/${supplierId}/products`),
  });
  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={t('parties.supplier_products')}
        hint={t('parties.supplier_products_hint')}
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
      ) : products.data.length === 0 ? (
        <EmptyState
          title={t('parties.no_supplier_products')}
          hint={t('parties.no_supplier_products_hint')}
        />
      ) : (
        <ul className="divide-y divide-ink-100">
          {products.data.map((product) => (
            <li key={product.id}>
              <Link
                to={`/products/${product.id}`}
                className="flex flex-wrap items-center gap-2 px-4 py-3 text-xs hover:bg-ink-50"
              >
                <span className="font-mono text-ink-500" dir="ltr">
                  {product.product_code}
                </span>
                <span className="font-medium text-ink-900" dir="auto">
                  {product.commercial_name}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function SupplierPage() {
  const { t } = useTranslation();
  const { supplierId = '' } = useParams();
  const session = useSession();
  const [editing, setEditing] = useState(false);
  const supplier = useQuery({
    queryKey: ['supplier', supplierId],
    queryFn: () => api.getAt<ApiSupplier>(`/api/v1/suppliers/${supplierId}`),
  });

  const back = (
    <Link
      to="/suppliers"
      className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
    >
      <ArrowLeft className="size-3.5 rtl:rotate-180" aria-hidden />
      {t('parties.back_suppliers')}
    </Link>
  );
  if (supplier.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (supplier.isError) {
    return (
      <div className="space-y-4">
        {back}
        <ErrorState
          title={t('common.error_title')}
          message={adminErrorMessage(supplier.error, t)}
          onRetry={() => void supplier.refetch()}
          retryLabel={t('common.retry')}
        />
      </div>
    );
  }
  const item = supplier.data;

  return (
    <div className="space-y-4">
      {back}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3 p-4">
          <div className="min-w-0 space-y-1">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-ink-500" dir="ltr">
                {item.supplier_code}
              </span>
              <Badge tone={item.status === 'active' ? 'success' : 'neutral'}>
                {t(`parties.status_${item.status}`)}
              </Badge>
            </p>
            <h2 className="text-lg font-semibold text-ink-900" dir="auto">
              {item.display_name || item.legal_name}
            </h2>
            {item.display_name ? (
              <p className="text-sm text-ink-600" dir="auto">
                {item.legal_name}
              </p>
            ) : null}
          </div>
          {can(session, 'suppliers.manage') && !editing ? (
            <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
              {t('admin.edit')}
            </Button>
          ) : null}
        </div>
      </Card>
      {editing ? (
        <EditSupplier supplier={item} onDone={() => setEditing(false)} />
      ) : (
        <Card>
          <CardHeader title={t('parties.contact_title')} />
          <FactList
            fields={SUPPLIER_FIELDS.filter((f) => !f.createOnly)}
            record={item as unknown as Record<string, unknown>}
          />
        </Card>
      )}
      {can(session, 'products.read') ? <Products supplierId={item.id} /> : null}
    </div>
  );
}
