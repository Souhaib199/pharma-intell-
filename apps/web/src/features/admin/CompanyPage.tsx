import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import {
  Button,
  Card,
  CardHeader,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import {
  type ApiIdentity,
  type ApiTenant,
  type GeneralDraft,
  IDENTITY_FIELDS,
  type IdentityDraft,
  LTR_IDENTITY_FIELDS,
  adminErrorMessage,
  capitalInvalid,
  generalDraft,
  generalPatch,
  identityBody,
  identityChanged,
  identityDraft,
} from './admin-data';

function Saved({ failure, saved }: { failure: string | null; saved: boolean }) {
  const { t } = useTranslation();
  if (failure) {
    return (
      <p role="alert" dir="auto" className="text-xs text-danger-700">
        {failure}
      </p>
    );
  }
  return saved ? (
    <p role="status" className="text-xs text-accent-700">
      {t('admin.saved')}
    </p>
  ) : null;
}

function GeneralForm({ tenant, manage }: { tenant: ApiTenant; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<GeneralDraft>(() => generalDraft(tenant));
  const [failure, setFailure] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const patch = generalPatch(tenant, draft);
  const set = (change: Partial<GeneralDraft>) => {
    setSaved(false);
    setDraft({ ...draft, ...change });
  };

  const save = useMutation({
    mutationFn: () => api.patch<ApiTenant>('/api/v1/admin/tenant', patch),
    onSuccess: async () => {
      setFailure(null);
      setSaved(true);
      await queryClient.invalidateQueries({ queryKey: ['admin-tenant'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('admin.general_title')} hint={t('admin.general_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (patch) save.mutate();
        }}
      >
        <Field label={t('admin.legal_name')} required>
          <Input
            dir="auto"
            disabled={!manage}
            value={draft.legalName}
            onChange={(e) => set({ legalName: e.target.value })}
          />
        </Field>
        <Field label={t('admin.display_name')} required>
          <Input
            dir="auto"
            disabled={!manage}
            value={draft.displayName}
            onChange={(e) => set({ displayName: e.target.value })}
          />
        </Field>
        <Field label={t('admin.country_code')} required>
          <Input
            dir="ltr"
            maxLength={2}
            disabled={!manage}
            value={draft.countryCode}
            onChange={(e) => set({ countryCode: e.target.value })}
          />
        </Field>
        <Field label={t('admin.currency_code')} required>
          <Input
            dir="ltr"
            maxLength={3}
            disabled={!manage}
            value={draft.currencyCode}
            onChange={(e) => set({ currencyCode: e.target.value })}
          />
        </Field>
        <Field label={t('admin.timezone')} required>
          <Input
            dir="ltr"
            disabled={!manage}
            value={draft.timezone}
            onChange={(e) => set({ timezone: e.target.value })}
          />
        </Field>
        <Field label={t('admin.slug')}>
          <Input dir="ltr" disabled value={tenant.slug} />
        </Field>
        {manage ? (
          <div className="flex items-center gap-3 sm:col-span-2">
            <Button type="submit" size="sm" loading={save.isPending} disabled={!patch}>
              {t('common.save')}
            </Button>
            <Saved failure={failure} saved={saved} />
          </div>
        ) : null}
      </form>
    </Card>
  );
}

function IdentityForm({ identity, manage }: { identity: ApiIdentity; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<IdentityDraft>(() => identityDraft(identity));
  const [failure, setFailure] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const badCapital = capitalInvalid(draft.share_capital);
  const ready = !badCapital && identityChanged(identity, draft);

  const save = useMutation({
    mutationFn: () => api.put<ApiIdentity>('/api/v1/admin/tenant/identity', identityBody(draft)),
    onSuccess: async () => {
      setFailure(null);
      setSaved(true);
      await queryClient.invalidateQueries({ queryKey: ['admin-identity'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('admin.identity_title')} hint={t('admin.identity_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) save.mutate();
        }}
      >
        {IDENTITY_FIELDS.map((field) => (
          <div key={field} className={field === 'postal_address' ? 'sm:col-span-2' : undefined}>
            <Field
              label={t(`admin.field_${field}`)}
              error={field === 'share_capital' && badCapital ? t('admin.capital_wrong') : undefined}
            >
              <Input
                dir={LTR_IDENTITY_FIELDS.has(field) ? 'ltr' : 'auto'}
                inputMode={field === 'share_capital' ? 'decimal' : undefined}
                type={field === 'business_email' ? 'email' : 'text'}
                className={field === 'share_capital' ? 'tabular-nums' : undefined}
                disabled={!manage}
                value={draft[field]}
                onChange={(e) => {
                  setSaved(false);
                  setDraft({ ...draft, [field]: e.target.value });
                }}
              />
            </Field>
          </div>
        ))}
        {manage ? (
          <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-3">
            <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
              {t('common.save')}
            </Button>
            <Saved failure={failure} saved={saved} />
          </div>
        ) : null}
      </form>
    </Card>
  );
}

export function CompanyPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'tenant.manage');
  const tenant = useQuery({
    queryKey: ['admin-tenant'],
    queryFn: () => api.getAt<ApiTenant>('/api/v1/admin/tenant'),
  });
  const identity = useQuery({
    queryKey: ['admin-identity'],
    queryFn: () => api.getAt<ApiIdentity>('/api/v1/admin/tenant/identity'),
  });

  if (tenant.isPending || identity.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (tenant.isError || identity.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={adminErrorMessage(tenant.error ?? identity.error, t)}
        onRetry={() => {
          void tenant.refetch();
          void identity.refetch();
        }}
        retryLabel={t('common.retry')}
      />
    );
  }
  return (
    <div className="space-y-4">
      <GeneralForm tenant={tenant.data} manage={manage} />
      <IdentityForm identity={identity.data} manage={manage} />
    </div>
  );
}
