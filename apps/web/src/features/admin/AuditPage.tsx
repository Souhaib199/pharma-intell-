import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import {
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
import { type ApiUser, type Page, adminErrorMessage, fullName } from './admin-data';
import {
  type ApiAuditEvent,
  type AuditFilter,
  EMPTY_FILTER,
  actionLabel,
  auditQuery,
  metadataEntries,
} from './audit-data';

const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

const PAGE_SIZE = 50;

export function AuditPage() {
  const { t, i18n } = useTranslation();
  const session = useSession();
  const readUsers = can(session, 'users.read');
  const [filter, setFilter] = useState<AuditFilter>(EMPTY_FILTER);
  const [page, setPage] = useState(1);
  const set = (change: Partial<AuditFilter>) => {
    setFilter({ ...filter, ...change });
    setPage(1);
  };

  const users = useQuery({
    queryKey: ['admin-users', 'all'],
    enabled: readUsers,
    queryFn: () => api.getAt<Page<ApiUser>>('/api/v1/admin/users', { page: 1, page_size: 100 }),
  });
  const people = new Map((users.data?.items ?? []).map((user) => [user.id, fullName(user)]));

  const events = useQuery({
    queryKey: ['audit-events', filter, page],
    queryFn: () =>
      api.getAt<Page<ApiAuditEvent>>(
        '/api/v1/admin/audit-events',
        auditQuery(filter, page, PAGE_SIZE),
      ),
  });
  const items = events.data?.items ?? [];
  const total = events.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const when = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  return (
    <div className="space-y-4">
      <Card>
        <form className="grid gap-4 p-4 sm:grid-cols-3" onSubmit={(e) => e.preventDefault()}>
          {readUsers ? (
            <Field label={t('audit.who')}>
              <select
                className={SELECT}
                value={filter.actor}
                onChange={(e) => set({ actor: e.target.value })}
              >
                <option value="">{t('audit.everyone')}</option>
                {(users.data?.items ?? []).map((user) => (
                  <option key={user.id} value={user.id}>
                    {fullName(user)}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}
          <Field label={t('audit.from')}>
            <Input
              type="date"
              dir="ltr"
              value={filter.from}
              onChange={(e) => set({ from: e.target.value })}
            />
          </Field>
          <Field label={t('audit.to')}>
            <Input
              type="date"
              dir="ltr"
              value={filter.to}
              onChange={(e) => set({ to: e.target.value })}
            />
          </Field>
        </form>
      </Card>

      <Card className="overflow-hidden">
        <CardHeader title={t('audit.list_title')} hint={t('audit.count', { count: total })} />
        {events.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : events.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={adminErrorMessage(events.error, t)}
            onRetry={() => void events.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : items.length === 0 ? (
          <EmptyState title={t('audit.none')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((event) => (
              <li key={event.id} className="space-y-1 px-4 py-3 text-xs">
                <p className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium text-ink-900">
                    {actionLabel(event.action_code, t)}
                  </span>
                  <time className="text-ink-500 tabular-nums" dateTime={event.occurred_at}>
                    {when.format(new Date(event.occurred_at))}
                  </time>
                </p>
                <p className="text-ink-600" dir="auto">
                  {people.get(event.actor_user_id) ?? t('audit.someone')}
                </p>
                {metadataEntries(event.metadata).length > 0 ? (
                  <p className="flex flex-wrap gap-x-3 text-ink-500" dir="ltr">
                    {metadataEntries(event.metadata).map(([key, value]) => (
                      <span key={key}>
                        {key}: <span className="font-mono">{value}</span>
                      </span>
                    ))}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {pages > 1 ? (
          <div className="flex items-center justify-end gap-2 border-t border-ink-100 px-4 py-2 text-xs">
            <Button
              size="sm"
              variant="ghost"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              ‹
            </Button>
            <span className="tabular-nums">
              {t('common.page')} {page} {t('common.of')} {pages}
            </span>
            <Button
              size="sm"
              variant="ghost"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              ›
            </Button>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
