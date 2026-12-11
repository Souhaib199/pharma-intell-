import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { FileUp, Plus } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { Badge, Button, Card, CardHeader } from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { type Page, adminErrorMessage } from '../admin/admin-data';
import { PartyFields } from './PartyForm';
import { PartyList, SearchBar, useSearchState } from './PartyList';
import {
  type ApiSupplier,
  type Draft,
  SUPPLIER_FIELDS,
  createBody,
  draftOf,
  draftProblem,
} from './party-data';

const STATUSES = ['active', 'inactive'] as const;

function AddSupplier({ onCancel }: { onCancel: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>({
    ...draftOf(null, SUPPLIER_FIELDS),
    country_code: 'DZ',
  });
  const [failure, setFailure] = useState<string | null>(null);
  const body = createBody(draft, SUPPLIER_FIELDS);
  const problem = draftProblem(draft, SUPPLIER_FIELDS, true);
  const touched = Object.entries(draft).some(
    ([key, value]) => key !== 'country_code' && value.trim() !== '',
  );

  const add = useMutation({
    mutationFn: () => api.post<ApiSupplier>('/api/v1/suppliers', body),
    onSuccess: async (supplier) => {
      await queryClient.invalidateQueries({ queryKey: ['suppliers'] });
      void navigate(`/suppliers/${supplier.id}`);
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('parties.add_supplier')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) add.mutate();
        }}
      >
        <PartyFields
          fields={SUPPLIER_FIELDS}
          draft={draft}
          set={(change) => setDraft({ ...draft, ...change })}
          creating
        />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
            <Plus className="size-3.5" aria-hidden />
            {t('parties.add_supplier')}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
          {problem && touched ? <p className="text-xs text-ink-500">{t(problem)}</p> : null}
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

export function SuppliersPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'suppliers.manage');
  const [adding, setAdding] = useState(false);
  const search = useSearchState();

  const suppliers = useQuery({
    queryKey: ['suppliers', search.term, search.status, search.page],
    queryFn: () =>
      api.getAt<Page<ApiSupplier>>('/api/v1/suppliers', {
        page: search.page,
        page_size: search.pageSize,
        search: search.term,
        status: search.status,
      }),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="space-y-4">
      {manage ? (
        adding ? (
          <AddSupplier onCancel={() => setAdding(false)} />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setAdding(true)}>
              <Plus className="size-3.5" aria-hidden />
              {t('parties.add_supplier')}
            </Button>
            <Link
              to="/imports"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-medium text-brand-700 ring-1 ring-ink-200 hover:bg-ink-50"
            >
              <FileUp className="size-3.5" aria-hidden />
              {t('parties.import')}
            </Link>
          </div>
        )
      ) : null}
      <Card className="overflow-hidden">
        <CardHeader
          title={t('parties.suppliers_title')}
          hint={t('parties.supplier_count', { count: suppliers.data?.total ?? 0 })}
        />
        <SearchBar
          search={search}
          statuses={STATUSES}
          placeholder={t('parties.search_suppliers')}
        />
        <PartyList
          query={suppliers}
          search={search}
          empty={t('parties.no_suppliers')}
          emptyHint={manage ? t('parties.no_suppliers_hint') : undefined}
          errorMessage={(error) => adminErrorMessage(error, t)}
          render={(supplier) => (
            <Link
              to={`/suppliers/${supplier.id}`}
              className={cn(
                'flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 text-xs hover:bg-ink-50',
                supplier.status !== 'active' && 'text-ink-500',
              )}
            >
              <div className="min-w-0 space-y-0.5">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-ink-500" dir="ltr">
                    {supplier.supplier_code}
                  </span>
                  <span className="font-medium text-ink-900" dir="auto">
                    {supplier.display_name || supplier.legal_name}
                  </span>
                  {supplier.status !== 'active' ? (
                    <Badge>{t(`parties.status_${supplier.status}`)}</Badge>
                  ) : null}
                </p>
                <p className="text-ink-600" dir="ltr">
                  {[supplier.country_code, supplier.business_phone].filter(Boolean).join(' · ')}
                </p>
              </div>
              <span className="tabular-nums text-ink-700">
                {t('parties.product_count', { count: supplier.product_count ?? 0 })}
              </span>
            </Link>
          )}
        />
      </Card>
    </div>
  );
}
