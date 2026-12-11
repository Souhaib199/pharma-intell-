import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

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
  type ApiPermission,
  type ApiRole,
  type Page,
  adminErrorMessage,
  groupPermissions,
  permissionLabel,
  roleKeyFor,
  samePermissions,
} from './admin-data';

type Mode = { kind: 'create' } | { kind: 'edit'; role: ApiRole };

function PermissionPicker({
  catalogue,
  chosen,
  onChange,
}: {
  catalogue: readonly ApiPermission[];
  chosen: readonly string[];
  onChange: (codes: string[]) => void;
}) {
  const { t } = useTranslation();
  const set = new Set(chosen);
  const toggle = (code: string) => {
    const next = new Set(set);
    if (next.has(code)) next.delete(code);
    else next.add(code);
    onChange([...next].sort());
  };
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {groupPermissions(catalogue).map((group) => (
        <fieldset key={group.area} className="rounded-lg p-3 ring-1 ring-ink-100">
          <legend className="px-1 text-xs font-medium text-ink-700">
            {t(`admin.area_${group.area}`, { defaultValue: group.area })}
          </legend>
          {group.codes.map((code) => (
            <label key={code} className="flex items-center gap-2 py-0.5 text-xs text-ink-700">
              <input
                type="checkbox"
                className="size-3.5 accent-brand-600"
                checked={set.has(code)}
                onChange={() => toggle(code)}
              />
              <span>{permissionLabel(code, t)}</span>
            </label>
          ))}
        </fieldset>
      ))}
    </div>
  );
}

function RoleForm({
  mode,
  catalogue,
  onDone,
}: {
  mode: Mode;
  catalogue: readonly ApiPermission[];
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const before = mode.kind === 'edit' ? mode.role : null;
  const [name, setName] = useState(before?.name ?? '');
  const [description, setDescription] = useState(before?.description ?? '');
  const [codes, setCodes] = useState<string[]>(before ? [...before.permission_codes].sort() : []);
  const [failure, setFailure] = useState<string | null>(null);

  const patch: Record<string, unknown> = {};
  if (before) {
    if (name.trim() && name.trim() !== before.name) patch.name = name.trim();
    // The server reads an empty description as "no change", so a description
    // can be replaced here but not emptied.
    if (description.trim() && description.trim() !== (before.description ?? '')) {
      patch.description = description.trim();
    }
    if (!samePermissions(codes, before.permission_codes)) patch.permission_codes = codes;
  }
  const ready = before
    ? Object.keys(patch).length > 0 && Boolean(name.trim())
    : Boolean(name.trim());

  const save = useMutation({
    mutationFn: () =>
      before
        ? api.patch<ApiRole>(`/api/v1/admin/roles/${before.id}`, patch)
        : api.post<ApiRole>('/api/v1/admin/roles', {
            name: name.trim(),
            key: roleKeyFor(name),
            description: description.trim() || null,
            permission_codes: codes,
          }),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['admin-roles'] });
      await queryClient.invalidateQueries({ queryKey: ['admin-user-roles'] });
      if (!before) {
        setName('');
        setDescription('');
        setCodes([]);
      }
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader
        title={before ? t('admin.edit_role', { role: before.name }) : t('admin.add_role')}
        hint={t('admin.role_hint')}
      />
      <form
        className="space-y-4 p-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) save.mutate();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('admin.role_name')} required>
            <Input dir="auto" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label={t('admin.role_description')}>
            <Input
              dir="auto"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </Field>
        </div>
        <div>
          <p className="mb-2 text-xs font-medium text-ink-700">
            {t('admin.permissions_chosen', { count: codes.length })}
          </p>
          <PermissionPicker catalogue={catalogue} chosen={codes} onChange={setCodes} />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
            {t('common.save')}
          </Button>
          {before ? (
            <Button type="button" size="sm" variant="ghost" onClick={onDone}>
              {t('common.cancel')}
            </Button>
          ) : null}
          {failure ? (
            <p role="alert" dir="auto" className="text-xs text-danger-700">
              {failure}
            </p>
          ) : null}
        </div>
      </form>
    </Card>
  );
}

function StatusButton({ role }: { role: ApiRole }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<string | null>(null);
  const next = role.status === 'active' ? 'inactive' : 'active';
  const toggle = useMutation({
    mutationFn: () => api.patch<ApiRole>(`/api/v1/admin/roles/${role.id}`, { status: next }),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['admin-roles'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });
  return (
    <>
      <Button size="sm" variant="ghost" loading={toggle.isPending} onClick={() => toggle.mutate()}>
        {next === 'inactive' ? t('admin.deactivate') : t('admin.reactivate')}
      </Button>
      {failure ? (
        <p role="alert" dir="auto" className="basis-full text-end text-xs text-danger-700">
          {failure}
        </p>
      ) : null}
    </>
  );
}

export function RolesPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'roles.manage');
  const [mode, setMode] = useState<Mode>({ kind: 'create' });
  const roles = useQuery({
    queryKey: ['admin-roles'],
    queryFn: () => api.getAt<Page<ApiRole>>('/api/v1/admin/roles', { page: 1, page_size: 100 }),
  });
  const catalogue = useQuery({
    queryKey: ['admin-permissions'],
    queryFn: () => api.getAt<ApiPermission[]>('/api/v1/admin/permissions'),
  });
  const items = [...(roles.data?.items ?? [])].sort(
    (a, b) =>
      Number(a.status !== 'active') - Number(b.status !== 'active') || a.name.localeCompare(b.name),
  );

  if (roles.isPending || catalogue.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (roles.isError || catalogue.isError) {
    return (
      <ErrorState
        title={t('common.error_title')}
        message={adminErrorMessage(roles.error ?? catalogue.error, t)}
        onRetry={() => {
          void roles.refetch();
          void catalogue.refetch();
        }}
        retryLabel={t('common.retry')}
      />
    );
  }

  return (
    <div className="space-y-4">
      {manage ? (
        <RoleForm
          key={mode.kind === 'create' ? 'create' : mode.role.id}
          mode={mode}
          catalogue={catalogue.data ?? []}
          onDone={() => setMode({ kind: 'create' })}
        />
      ) : null}
      <Card className="overflow-hidden">
        <CardHeader title={t('admin.roles_title')} hint={t('admin.roles_list_hint')} />
        {items.length === 0 ? (
          <EmptyState title={t('admin.no_roles_yet')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((role) => (
              <li
                key={role.id}
                className={cn(
                  'flex flex-wrap items-start justify-between gap-3 px-4 py-3 text-xs',
                  role.status !== 'active' && 'bg-ink-50/50 text-ink-500',
                )}
              >
                <div className="min-w-0 space-y-1">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-ink-900" dir="auto">
                      {role.name}
                    </span>
                    <span className="text-ink-400" dir="ltr">
                      {role.key}
                    </span>
                    {role.status !== 'active' ? <Badge>{t('admin.status_inactive')}</Badge> : null}
                  </p>
                  {role.description ? (
                    <p className="text-ink-600" dir="auto">
                      {role.description}
                    </p>
                  ) : null}
                  <p className="text-ink-500">
                    {t('admin.permissions_count', { count: role.permission_codes.length })}
                  </p>
                </div>
                {manage ? (
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setMode({ kind: 'edit', role });
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                      }}
                    >
                      {t('admin.edit')}
                    </Button>
                    <StatusButton role={role} />
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
