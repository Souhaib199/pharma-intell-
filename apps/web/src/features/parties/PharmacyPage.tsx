import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Copy, Send } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { isoDate, money } from '../../lib/format';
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
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { adminErrorMessage } from '../admin/admin-data';
import { SELECT } from '../products/ProductForm';
import { Fact, FactList, PartyFields, StatusField } from './PartyForm';
import {
  type ApiInvitation,
  type ApiPharmacy,
  type ApiPortalAccess,
  type ApiTerms,
  type Draft,
  PHARMACY_FIELDS,
  PHARMACY_LEGAL_FIELDS,
  PORTAL_ROLES,
  type PortalRole,
  type TermsDraft,
  draftOf,
  draftProblem,
  inviteLink,
  missingForInvoice,
  patchBody,
  termsDraft,
  termsPatch,
  termsProblem,
} from './party-data';

const ALL_FIELDS = [...PHARMACY_FIELDS, ...PHARMACY_LEGAL_FIELDS];
const STATUSES = ['active', 'inactive', 'suspended'] as const;
type Tab = 'details' | 'credit' | 'portal';

function EditPharmacy({ pharmacy, onDone }: { pharmacy: ApiPharmacy; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const record = pharmacy as unknown as Record<string, unknown>;
  const [draft, setDraft] = useState<Draft>(draftOf(record, ALL_FIELDS));
  const [failure, setFailure] = useState<string | null>(null);
  const patch = patchBody(record, draft, ALL_FIELDS);
  const problem = draftProblem(draft, ALL_FIELDS, false);
  const set = (change: Draft) => setDraft({ ...draft, ...change });

  const save = useMutation({
    mutationFn: () => api.patch<ApiPharmacy>(`/api/v1/pharmacies/${pharmacy.id}`, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['pharmacy', pharmacy.id] });
      await queryClient.invalidateQueries({ queryKey: ['pharmacies'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('parties.edit_pharmacy')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (patch) save.mutate();
        }}
      >
        <PartyFields fields={PHARMACY_FIELDS} draft={draft} set={set} creating={false} />
        <StatusField
          value={draft.status ?? pharmacy.status}
          statuses={STATUSES}
          set={(status) => set({ status })}
        />
        <p className="text-xs font-medium text-ink-700 sm:col-span-2 lg:col-span-4">
          {t('parties.legal_title')}
          <span className="block font-normal text-ink-500">{t('parties.legal_hint')}</span>
        </p>
        <PartyFields fields={PHARMACY_LEGAL_FIELDS} draft={draft} set={set} creating={false} />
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

function Details({ pharmacy }: { pharmacy: ApiPharmacy }) {
  const { t } = useTranslation();
  const record = pharmacy as unknown as Record<string, unknown>;
  return (
    <>
      <Card>
        <CardHeader title={t('parties.contact_title')} />
        <FactList fields={PHARMACY_FIELDS.filter((f) => !f.createOnly)} record={record} />
      </Card>
      <Card>
        <CardHeader title={t('parties.legal_title')} hint={t('parties.legal_hint')} />
        <FactList fields={PHARMACY_LEGAL_FIELDS} record={record} />
      </Card>
    </>
  );
}

function Credit({ pharmacyId, manage }: { pharmacyId: string; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const path = `/api/v1/finance/credit-control/customers/${pharmacyId}/terms`;
  const terms = useQuery({
    queryKey: ['terms', pharmacyId],
    queryFn: () => api.getAt<ApiTerms>(path),
  });
  const [draft, setDraft] = useState<TermsDraft | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (patch: Record<string, unknown>) => api.patch<ApiTerms>(path, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['terms', pharmacyId] });
      setDraft(null);
      setFailure(null);
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  if (terms.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (terms.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={adminErrorMessage(terms.error, t)}
        onRetry={() => void terms.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  const current = terms.data;
  const own = current.source === 'customer';

  if (draft) {
    const patch = termsPatch(current, draft);
    const problem = termsProblem(draft);
    return (
      <Card>
        <CardHeader title={t('parties.credit_edit')} hint={t('parties.credit_edit_hint')} />
        <form
          className="grid gap-4 p-4 sm:grid-cols-3"
          autoComplete="off"
          onSubmit={(event) => {
            event.preventDefault();
            if (patch) save.mutate(patch);
          }}
        >
          <Field label={t('parties.days_to_pay')}>
            <Input
              inputMode="numeric"
              dir="ltr"
              placeholder={String(current.payment_term_days)}
              value={draft.days}
              onChange={(event) => setDraft({ ...draft, days: event.target.value })}
            />
          </Field>
          <Field label={t('parties.grace_days')}>
            <Input
              inputMode="numeric"
              dir="ltr"
              placeholder={String(current.grace_period_days)}
              value={draft.grace}
              onChange={(event) => setDraft({ ...draft, grace: event.target.value })}
            />
          </Field>
          <Field label={t('parties.credit_limit')}>
            <Input
              inputMode="decimal"
              dir="ltr"
              placeholder={t('parties.no_limit')}
              value={draft.limit}
              onChange={(event) => setDraft({ ...draft, limit: event.target.value })}
            />
          </Field>
          <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
            <Button type="submit" size="sm" loading={save.isPending} disabled={!patch}>
              {t('common.save')}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setDraft(null)}>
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

  return (
    <Card>
      <CardHeader
        title={t('parties.credit_title')}
        hint={own ? t('parties.terms_own') : t('parties.terms_company')}
      />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4 text-xs sm:grid-cols-3">
        <Fact
          label={t('parties.days_to_pay')}
          value={t('parties.days', { count: current.payment_term_days })}
        />
        <Fact
          label={t('parties.grace_days')}
          value={t('parties.days', { count: current.grace_period_days })}
        />
        <Fact
          label={t('parties.credit_limit')}
          value={current.credit_limit ? money(current.credit_limit) : t('parties.no_limit')}
        />
      </dl>
      {manage ? (
        <div className="border-t border-ink-100 px-4 py-3">
          <Button size="sm" variant="secondary" onClick={() => setDraft(termsDraft(current))}>
            {t('parties.credit_change')}
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

function CopyLink({ url }: { url: string }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const link = inviteLink(url, window.location.origin);
  return (
    <div className="space-y-2 rounded-lg bg-brand-50 p-3 text-xs ring-1 ring-brand-100">
      <p className="text-ink-700">{t('parties.invite_ready')}</p>
      <p className="break-all font-mono text-ink-900" dir="ltr">
        {link}
      </p>
      <Button
        type="button"
        size="sm"
        variant="secondary"
        onClick={() => {
          void navigator.clipboard?.writeText(link).then(() => setCopied(true));
        }}
      >
        <Copy className="size-3.5" aria-hidden />
        {copied ? t('parties.copied') : t('parties.copy_link')}
      </Button>
    </div>
  );
}

function pending(invitation: ApiInvitation): boolean {
  return !invitation.accepted_at && !invitation.revoked_at;
}

function Portal({ pharmacyId }: { pharmacyId: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const base = `/api/v1/pharmacies/${pharmacyId}/portal-access`;
  const access = useQuery({
    queryKey: ['portal-access', pharmacyId],
    queryFn: () => api.getAt<ApiPortalAccess>(base),
  });
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<PortalRole>('buyer');
  const [link, setLink] = useState<{ id: string; url: string } | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['portal-access', pharmacyId] });
  const onError = (error: unknown) => setFailure(adminErrorMessage(error, t));

  const invite = useMutation({
    mutationFn: () => api.post<ApiInvitation>(`${base}/invitations`, { email: email.trim(), role }),
    onSuccess: async (invitation) => {
      setEmail('');
      setFailure(null);
      if (invitation.invitation_url) setLink({ id: invitation.id, url: invitation.invitation_url });
      await refresh();
    },
    onError,
  });
  const act = useMutation({
    mutationFn: async ({ path, regenerate }: { path: string; regenerate?: boolean }) => {
      const result = await api.post<ApiInvitation | undefined>(path);
      return regenerate ? result : undefined;
    },
    onSuccess: async (invitation) => {
      setFailure(null);
      if (invitation?.invitation_url)
        setLink({ id: invitation.id, url: invitation.invitation_url });
      await refresh();
    },
    onError,
  });

  if (access.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (access.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={adminErrorMessage(access.error, t)}
        onRetry={() => void access.refetch()}
        retryLabel={t('common.retry')}
      />
    );
  }
  const invitations = access.data.invitations.filter(pending);
  const members = access.data.members;
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title={t('parties.invite_title')} hint={t('parties.invite_hint')} />
        <form
          className="grid gap-4 p-4 sm:grid-cols-3"
          autoComplete="off"
          onSubmit={(event) => {
            event.preventDefault();
            if (emailOk) invite.mutate();
          }}
        >
          <div className="sm:col-span-2">
            <Field label={t('parties.email')} required>
              <Input
                type="email"
                dir="ltr"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
          </div>
          <Field label={t('parties.portal_role')}>
            <select
              className={SELECT}
              value={role}
              onChange={(event) => setRole(event.target.value as PortalRole)}
            >
              {PORTAL_ROLES.map((value) => (
                <option key={value} value={value}>
                  {t(`parties.role_${value}`)}
                </option>
              ))}
            </select>
          </Field>
          <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
            <Button type="submit" size="sm" loading={invite.isPending} disabled={!emailOk}>
              <Send className="size-3.5 rtl:-scale-x-100" aria-hidden />
              {t('parties.invite')}
            </Button>
            {failure ? (
              <p role="alert" dir="auto" className="basis-full text-xs text-danger-700">
                {failure}
              </p>
            ) : null}
          </div>
          {link && !invitations.some((item) => item.id === link.id) ? null : link ? (
            <div className="sm:col-span-3">
              <CopyLink url={link.url} />
            </div>
          ) : null}
        </form>
      </Card>
      <Card className="overflow-hidden">
        <CardHeader title={t('parties.pending_title')} />
        {invitations.length === 0 ? (
          <EmptyState title={t('parties.no_pending')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {invitations.map((invitation) => (
              <li
                key={invitation.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs"
              >
                <span className="min-w-0 space-y-0.5">
                  <span className="block truncate font-medium text-ink-900" dir="ltr">
                    {invitation.email}
                  </span>
                  <span className="block text-ink-500">
                    {t(`parties.role_${invitation.role}`)} ·{' '}
                    {t('parties.expires_on', { date: isoDate(invitation.expires_at) })}
                  </span>
                </span>
                <span className="flex gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={act.isPending}
                    onClick={() =>
                      act.mutate({
                        path: `${base}/invitations/${invitation.id}/regenerate`,
                        regenerate: true,
                      })
                    }
                  >
                    {t('parties.new_link')}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={act.isPending}
                    onClick={() =>
                      act.mutate({ path: `${base}/invitations/${invitation.id}/revoke` })
                    }
                  >
                    {t('parties.cancel_invite')}
                  </Button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card className="overflow-hidden">
        <CardHeader title={t('parties.members_title')} />
        {members.length === 0 ? (
          <EmptyState title={t('parties.no_members')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {members.map((member) => (
              <li
                key={member.portal_user_id}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs',
                  member.status !== 'active' && 'text-ink-500',
                )}
              >
                <span className="min-w-0 space-y-0.5">
                  <span className="block truncate font-medium text-ink-900" dir="ltr">
                    {member.email}
                  </span>
                  <span className="flex items-center gap-2 text-ink-500">
                    {t(`parties.role_${member.role}`)}
                    {member.status !== 'active' ? (
                      <Badge>{t('parties.member_disabled')}</Badge>
                    ) : null}
                  </span>
                </span>
                <Button
                  size="sm"
                  variant={member.status === 'active' ? 'ghost' : 'secondary'}
                  disabled={act.isPending}
                  onClick={() =>
                    act.mutate({
                      path: `${base}/members/${member.portal_user_id}/${member.status === 'active' ? 'disable' : 'activate'}`,
                    })
                  }
                >
                  {member.status === 'active' ? t('parties.disable') : t('parties.enable')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export function PharmacyPage() {
  const { t } = useTranslation();
  const { pharmacyId = '' } = useParams();
  const session = useSession();
  const [editing, setEditing] = useState(false);
  const tabs: Tab[] = [
    'details',
    ...(can(session, 'finance.credit_control.read') ? (['credit'] as const) : []),
    ...(can(session, 'portal.access.manage') ? (['portal'] as const) : []),
  ];
  const [tab, setTab] = useState<Tab>('details');

  const pharmacy = useQuery({
    queryKey: ['pharmacy', pharmacyId],
    queryFn: () => api.getAt<ApiPharmacy>(`/api/v1/pharmacies/${pharmacyId}`),
  });

  const back = (
    <Link
      to="/pharmacies"
      className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
    >
      <ArrowLeft className="size-3.5 rtl:rotate-180" aria-hidden />
      {t('parties.back_pharmacies')}
    </Link>
  );

  if (pharmacy.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (pharmacy.isError) {
    return (
      <div className="space-y-4">
        {back}
        <ErrorState
          title={t('common.error_title')}
          message={adminErrorMessage(pharmacy.error, t)}
          onRetry={() => void pharmacy.refetch()}
          retryLabel={t('common.retry')}
        />
      </div>
    );
  }
  const item = pharmacy.data;
  const missing = missingForInvoice(item);

  return (
    <div className="space-y-4">
      {back}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3 p-4">
          <div className="min-w-0 space-y-1">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-ink-500" dir="ltr">
                {item.customer_code}
              </span>
              <Badge
                tone={
                  item.status === 'active'
                    ? 'success'
                    : item.status === 'suspended'
                      ? 'danger'
                      : 'neutral'
                }
              >
                {t(`parties.status_${item.status}`)}
              </Badge>
            </p>
            <h2 className="text-lg font-semibold text-ink-900" dir="auto">
              {item.trade_name || item.legal_name}
            </h2>
            {item.trade_name ? (
              <p className="text-sm text-ink-600" dir="auto">
                {item.legal_name}
              </p>
            ) : null}
          </div>
          {can(session, 'pharmacies.manage') && !editing ? (
            <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>
              {t('admin.edit')}
            </Button>
          ) : null}
        </div>
        {missing.length ? (
          <p className="flex items-start gap-2 border-t border-warn-100 bg-warn-100 px-4 py-2 text-xs text-warn-700">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            {t('parties.missing_hint', {
              what: missing.map((key) => t(`parties.${key}_short`)).join(' + '),
            })}
          </p>
        ) : null}
        {tabs.length > 1 && !editing ? (
          <div role="tablist" className="flex gap-1 border-t border-ink-100 px-2 pt-1">
            {tabs.map((key) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={cn(
                  'border-b-2 px-3 py-2 text-xs font-medium',
                  tab === key
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-ink-500 hover:text-ink-800',
                )}
              >
                {t(`parties.tab_${key}`)}
              </button>
            ))}
          </div>
        ) : null}
      </Card>
      {editing ? (
        <EditPharmacy pharmacy={item} onDone={() => setEditing(false)} />
      ) : tab === 'credit' ? (
        <Credit pharmacyId={item.id} manage={can(session, 'finance.credit_control.terms')} />
      ) : tab === 'portal' ? (
        <Portal pharmacyId={item.id} />
      ) : (
        <Details pharmacy={item} />
      )}
    </div>
  );
}
