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
  type ApiPharmacy,
  type Draft,
  PHARMACY_FIELDS,
  PHARMACY_LEGAL_FIELDS,
  createBody,
  draftOf,
  draftProblem,
  missingForInvoice,
} from './party-data';

const ADD_FIELDS = [...PHARMACY_FIELDS, ...PHARMACY_LEGAL_FIELDS];
const STATUSES = ['active', 'inactive', 'suspended'] as const;

function AddPharmacy({ onCancel }: { onCancel: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>(draftOf(null, ADD_FIELDS));
  const [failure, setFailure] = useState<string | null>(null);
  const body = createBody(draft, ADD_FIELDS);
  const problem = draftProblem(draft, ADD_FIELDS, true);
  const touched = Object.values(draft).some((value) => value.trim() !== '');

  const add = useMutation({
    mutationFn: () => api.post<ApiPharmacy>('/api/v1/pharmacies', body),
    onSuccess: async (pharmacy) => {
      await queryClient.invalidateQueries({ queryKey: ['pharmacies'] });
      void navigate(`/pharmacies/${pharmacy.id}`);
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('parties.add_pharmacy')} hint={t('parties.add_pharmacy_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) add.mutate();
        }}
      >
        <PartyFields
          fields={PHARMACY_FIELDS}
          draft={draft}
          set={(change) => setDraft({ ...draft, ...change })}
          creating
        />
        <p className="text-xs font-medium text-ink-700 sm:col-span-2 lg:col-span-4">
          {t('parties.legal_title')}
          <span className="block font-normal text-ink-500">{t('parties.legal_hint')}</span>
        </p>
        <PartyFields
          fields={PHARMACY_LEGAL_FIELDS}
          draft={draft}
          set={(change) => setDraft({ ...draft, ...change })}
          creating
        />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
            <Plus className="size-3.5" aria-hidden />
            {t('parties.add_pharmacy')}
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

export function PharmaciesPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'pharmacies.manage');
  const [adding, setAdding] = useState(false);
  const search = useSearchState();

  const pharmacies = useQuery({
    queryKey: ['pharmacies', search.term, search.status, search.page],
    queryFn: () =>
      api.getAt<Page<ApiPharmacy>>('/api/v1/pharmacies', {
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
          <AddPharmacy onCancel={() => setAdding(false)} />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setAdding(true)}>
              <Plus className="size-3.5" aria-hidden />
              {t('parties.add_pharmacy')}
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
          title={t('parties.pharmacies_title')}
          hint={t('parties.pharmacy_count', { count: pharmacies.data?.total ?? 0 })}
        />
        <SearchBar
          search={search}
          statuses={STATUSES}
          placeholder={t('parties.search_pharmacies')}
        />
        <PartyList
          query={pharmacies}
          search={search}
          empty={t('parties.no_pharmacies')}
          emptyHint={manage ? t('parties.no_pharmacies_hint') : undefined}
          errorMessage={(error) => adminErrorMessage(error, t)}
          render={(pharmacy) => {
            const missing = missingForInvoice(pharmacy);
            return (
              <Link
                to={`/pharmacies/${pharmacy.id}`}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 text-xs hover:bg-ink-50',
                  pharmacy.status !== 'active' && 'text-ink-500',
                )}
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-ink-500" dir="ltr">
                      {pharmacy.customer_code}
                    </span>
                    <span className="font-medium text-ink-900" dir="auto">
                      {pharmacy.trade_name || pharmacy.legal_name}
                    </span>
                    {pharmacy.status !== 'active' ? (
                      <Badge tone={pharmacy.status === 'suspended' ? 'danger' : 'neutral'}>
                        {t(`parties.status_${pharmacy.status}`)}
                      </Badge>
                    ) : null}
                  </p>
                  <p className="text-ink-600" dir="auto">
                    {[pharmacy.locality, pharmacy.region_name].filter(Boolean).join(', ') || '—'}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {missing.length ? (
                    <Badge tone="warn">
                      {t('parties.missing', {
                        what: missing.map((key) => t(`parties.${key}_short`)).join(' + '),
                      })}
                    </Badge>
                  ) : null}
                  {pharmacy.business_phone ? (
                    <span className="tabular-nums text-ink-700" dir="ltr">
                      {pharmacy.business_phone}
                    </span>
                  ) : null}
                </div>
              </Link>
            );
          }}
        />
      </Card>
    </div>
  );
}
