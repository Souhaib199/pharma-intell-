import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { UserPlus, X } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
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
import {
  type ApiRole,
  type ApiUser,
  EMPTY_USER,
  PASSWORD_MIN_LENGTH,
  type Page,
  type UserDraft,
  adminErrorMessage,
  fullName,
  orderUsers,
  userBody,
} from './admin-data';

const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

const PAGE_SIZE = 100;

function Failure({ message }: { message: string | null }) {
  return message ? (
    <p role="alert" dir="auto" className="basis-full text-xs text-danger-700">
      {message}
    </p>
  ) : null;
}

function AddUser() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<UserDraft>(EMPTY_USER);
  const [failure, setFailure] = useState<string | null>(null);
  const body = userBody(draft);
  const set = (change: Partial<UserDraft>) => setDraft({ ...draft, ...change });
  const short = draft.password.length > 0 && draft.password.length < PASSWORD_MIN_LENGTH;

  const add = useMutation({
    mutationFn: () => api.post<ApiUser>('/api/v1/admin/users', body),
    onSuccess: async () => {
      setFailure(null);
      setDraft(EMPTY_USER);
      await queryClient.invalidateQueries({ queryKey: ['admin-users'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('admin.add_user')} hint={t('admin.add_user_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) add.mutate();
        }}
      >
        <Field label={t('admin.first_name')} required>
          <Input
            dir="auto"
            value={draft.firstName}
            onChange={(e) => set({ firstName: e.target.value })}
          />
        </Field>
        <Field label={t('admin.last_name')} required>
          <Input
            dir="auto"
            value={draft.lastName}
            onChange={(e) => set({ lastName: e.target.value })}
          />
        </Field>
        <Field label={t('auth.email')} required>
          <Input
            type="email"
            dir="ltr"
            value={draft.email}
            onChange={(e) => set({ email: e.target.value })}
          />
        </Field>
        <Field
          label={t('admin.first_password')}
          required
          error={short ? t('admin.password_short', { count: PASSWORD_MIN_LENGTH }) : undefined}
        >
          <Input
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={draft.password}
            onChange={(e) => set({ password: e.target.value })}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
            <UserPlus className="size-3.5" aria-hidden />
            {t('admin.add_user')}
          </Button>
          <p className="text-xs text-ink-500">{t('admin.first_password_hint')}</p>
          <Failure message={failure} />
        </div>
      </form>
    </Card>
  );
}

function EditUser({ user, onDone }: { user: ApiUser; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [first, setFirst] = useState(user.first_name);
  const [last, setLast] = useState(user.last_name);
  const [email, setEmail] = useState(user.email);
  const [failure, setFailure] = useState<string | null>(null);
  const patch: Record<string, string> = {};
  if (first.trim() && first.trim() !== user.first_name) patch.first_name = first.trim();
  if (last.trim() && last.trim() !== user.last_name) patch.last_name = last.trim();
  if (email.trim() && email.trim() !== user.email) patch.email = email.trim();
  const ready = Object.keys(patch).length > 0 && Boolean(first.trim() && last.trim());

  const save = useMutation({
    mutationFn: () => api.patch<ApiUser>(`/api/v1/admin/users/${user.id}`, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['admin-users'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <form
      className="grid basis-full gap-3 sm:grid-cols-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) save.mutate();
      }}
    >
      <Field label={t('admin.first_name')} required>
        <Input dir="auto" value={first} onChange={(e) => setFirst(e.target.value)} />
      </Field>
      <Field label={t('admin.last_name')} required>
        <Input dir="auto" value={last} onChange={(e) => setLast(e.target.value)} />
      </Field>
      <Field label={t('auth.email')} required>
        <Input type="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <div className="flex flex-wrap items-center gap-2 sm:col-span-3">
        <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
          {t('common.save')}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>
          {t('common.cancel')}
        </Button>
        <Failure message={failure} />
      </div>
    </form>
  );
}

/** The roles one person holds, and, for whoever may, the means to change them. */
function UserRoles({ user, roles, manage }: { user: ApiUser; roles: ApiRole[]; manage: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [choice, setChoice] = useState('');
  const [failure, setFailure] = useState<string | null>(null);
  const held = useQuery({
    queryKey: ['admin-user-roles', user.id],
    queryFn: () => api.getAt<ApiRole[]>(`/api/v1/admin/users/${user.id}/roles`),
  });
  const heldIds = new Set((held.data ?? []).map((role) => role.id));
  const offer = roles.filter((role) => role.status === 'active' && !heldIds.has(role.id));

  const change = useMutation({
    mutationFn: ({ roleId, give }: { roleId: string; give: boolean }) =>
      give
        ? api.post(`/api/v1/admin/users/${user.id}/roles/${roleId}`)
        : api.remove(`/api/v1/admin/users/${user.id}/roles/${roleId}`),
    onSuccess: async () => {
      setFailure(null);
      setChoice('');
      await queryClient.invalidateQueries({ queryKey: ['admin-user-roles', user.id] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  if (held.isPending) return <p className="text-xs text-ink-400">{t('common.loading')}</p>;
  if (held.isError) return <Failure message={adminErrorMessage(held.error, t)} />;

  return (
    <div className="flex basis-full flex-wrap items-center gap-2">
      <span className="text-ink-500">{t('admin.roles_held')}</span>
      {(held.data ?? []).length === 0 ? (
        <span className="text-ink-400">{t('admin.no_roles')}</span>
      ) : null}
      {(held.data ?? []).map((role) => (
        <span
          key={role.id}
          className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-brand-800"
        >
          <span dir="auto">{role.name}</span>
          {manage ? (
            <button
              type="button"
              className="rounded-full p-0.5 hover:bg-brand-100"
              aria-label={t('admin.remove_role', { role: role.name })}
              onClick={() => change.mutate({ roleId: role.id, give: false })}
            >
              <X className="size-3" aria-hidden />
            </button>
          ) : null}
        </span>
      ))}
      {manage && offer.length > 0 ? (
        <span className="flex items-center gap-2">
          <select
            className={cn(SELECT, 'h-8 w-48')}
            value={choice}
            onChange={(e) => setChoice(e.target.value)}
            aria-label={t('admin.give_role')}
          >
            <option value="">{t('admin.give_role')}</option>
            {offer.map((role) => (
              <option key={role.id} value={role.id}>
                {role.name}
              </option>
            ))}
          </select>
          <Button
            size="sm"
            variant="secondary"
            disabled={!choice}
            loading={change.isPending}
            onClick={() => change.mutate({ roleId: choice, give: true })}
          >
            {t('admin.give')}
          </Button>
        </span>
      ) : null}
      <Failure message={failure} />
    </div>
  );
}

function StatusButton({ user }: { user: ApiUser }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<string | null>(null);
  const next = user.status === 'active' ? 'inactive' : 'active';
  const toggle = useMutation({
    mutationFn: () => api.patch<ApiUser>(`/api/v1/admin/users/${user.id}`, { status: next }),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['admin-users'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });
  return (
    <>
      <Button
        size="sm"
        variant={next === 'inactive' ? 'ghost' : 'secondary'}
        loading={toggle.isPending}
        onClick={() => toggle.mutate()}
      >
        {next === 'inactive' ? t('admin.deactivate') : t('admin.reactivate')}
      </Button>
      <Failure message={failure} />
    </>
  );
}

/**
 * For someone who lost the phone with their authenticator app. It removes the
 * second factor and signs them out everywhere; they set it up again after
 * signing in with their password. Asked twice because it weakens the account.
 */
function ResetMfa({ user }: { user: ApiUser }) {
  const { t } = useTranslation();
  const [sure, setSure] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const reset = useMutation({
    mutationFn: () => api.remove<{ removed: boolean }>(`/api/v1/admin/users/${user.id}/mfa`),
    onSuccess: (answer) => {
      setSure(false);
      setFailure(null);
      setResult(answer.removed ? t('admin.mfa_reset_done') : t('admin.mfa_reset_none'));
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });
  return (
    <>
      {sure ? (
        <>
          <Button
            size="sm"
            variant="danger"
            loading={reset.isPending}
            onClick={() => reset.mutate()}
          >
            {t('admin.mfa_reset_confirm')}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setSure(false)}>
            {t('common.cancel')}
          </Button>
        </>
      ) : (
        <Button
          size="sm"
          variant="ghost"
          title={t('admin.mfa_reset_hint')}
          onClick={() => {
            setResult(null);
            setSure(true);
          }}
        >
          {t('admin.mfa_reset')}
        </Button>
      )}
      {result ? (
        <p role="status" className="basis-full text-end text-xs text-accent-700">
          {result}
        </p>
      ) : null}
      <Failure message={failure} />
    </>
  );
}

export function UsersPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manageUsers = can(session, 'users.manage');
  const readRoles = can(session, 'roles.read');
  const manageRoles = can(session, 'roles.manage');
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);

  const users = useQuery({
    queryKey: ['admin-users', page],
    queryFn: () => api.getAt<Page<ApiUser>>('/api/v1/admin/users', { page, page_size: PAGE_SIZE }),
  });
  const roles = useQuery({
    queryKey: ['admin-roles'],
    enabled: readRoles,
    queryFn: () =>
      api.getAt<Page<ApiRole>>('/api/v1/admin/roles', { page: 1, page_size: PAGE_SIZE }),
  });
  const items = orderUsers(users.data?.items ?? []);
  const total = users.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-4">
      {manageUsers ? <AddUser /> : null}
      <Card className="overflow-hidden">
        <CardHeader
          title={t('admin.users_title')}
          hint={t('admin.users_count', { count: total })}
        />
        {users.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : users.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={adminErrorMessage(users.error, t)}
            onRetry={() => void users.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : items.length === 0 ? (
          <EmptyState title={t('admin.no_users')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((user) => (
              <li
                key={user.id}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs',
                  user.status !== 'active' && 'bg-ink-50/50 text-ink-500',
                )}
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-ink-900" dir="auto">
                      {fullName(user)}
                    </span>
                    {user.id === session?.id ? <Badge tone="brand">{t('admin.you')}</Badge> : null}
                    {user.status !== 'active' ? <Badge>{t('admin.status_inactive')}</Badge> : null}
                  </p>
                  <p className="text-ink-600" dir="ltr">
                    {user.email}
                  </p>
                </div>
                <div className="flex flex-wrap justify-end gap-2">
                  {readRoles ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setOpen(open === user.id ? null : user.id)}
                    >
                      {t('admin.roles_button')}
                    </Button>
                  ) : null}
                  {manageUsers ? (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => setEditing(user.id)}>
                        {t('admin.edit')}
                      </Button>
                      {user.id !== session?.id ? (
                        <>
                          <ResetMfa user={user} />
                          <StatusButton user={user} />
                        </>
                      ) : null}
                    </>
                  ) : null}
                </div>
                {editing === user.id ? (
                  <EditUser user={user} onDone={() => setEditing(null)} />
                ) : null}
                {open === user.id ? (
                  <UserRoles user={user} roles={roles.data?.items ?? []} manage={manageRoles} />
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
