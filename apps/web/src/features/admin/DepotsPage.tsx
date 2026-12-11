import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Lock, Plus } from 'lucide-react';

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
import { type Page, adminErrorMessage } from './admin-data';
import {
  type ApiDepot,
  type ApiLocation,
  type DepotDraft,
  EMPTY_DEPOT,
  EMPTY_LOCATION,
  LOCATION_TYPES,
  type LocationDraft,
  type LocationType,
  TEMPERATURE_CLASSES,
  type TemperatureClass,
  codeValid,
  depotCreateBody,
  depotDraft,
  depotPatch,
  locationCreateBody,
  locationDraft,
  locationPatch,
  orderDepots,
  orderLocations,
} from './depot-data';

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

/* ------------------------------------------------------------------ depots */

function DepotFields({
  draft,
  set,
  withCode,
}: {
  draft: DepotDraft;
  set: (change: Partial<DepotDraft>) => void;
  withCode: boolean;
}) {
  const { t } = useTranslation();
  const badCode = withCode && draft.code.trim() !== '' && !codeValid(draft.code);
  return (
    <>
      {withCode ? (
        <Field
          label={t('depots.code')}
          required
          error={badCode ? t('depots.code_wrong') : undefined}
        >
          <Input
            dir="ltr"
            value={draft.code}
            onChange={(e) => set({ code: e.target.value.toUpperCase() })}
          />
        </Field>
      ) : null}
      <Field label={t('depots.name')} required>
        <Input dir="auto" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </Field>
      <Field label={t('depots.region')}>
        <Input dir="auto" value={draft.region} onChange={(e) => set({ region: e.target.value })} />
      </Field>
      <Field label={t('depots.city')}>
        <Input dir="auto" value={draft.city} onChange={(e) => set({ city: e.target.value })} />
      </Field>
      <Field label={t('depots.address')}>
        <Input
          dir="auto"
          value={draft.address}
          onChange={(e) => set({ address: e.target.value })}
        />
      </Field>
    </>
  );
}

function AddDepot() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<DepotDraft>(EMPTY_DEPOT);
  const [failure, setFailure] = useState<string | null>(null);
  const body = depotCreateBody(draft);

  const add = useMutation({
    mutationFn: () => api.post<ApiDepot>('/api/v1/warehouses', body),
    onSuccess: async () => {
      setFailure(null);
      setDraft(EMPTY_DEPOT);
      await queryClient.invalidateQueries({ queryKey: ['depots'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('depots.add')} hint={t('depots.add_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-5"
        autoComplete="off"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) add.mutate();
        }}
      >
        <DepotFields draft={draft} set={(c) => setDraft({ ...draft, ...c })} withCode />
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-5">
          <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
            <Plus className="size-3.5" aria-hidden />
            {t('depots.add')}
          </Button>
          <Failure message={failure} />
        </div>
      </form>
    </Card>
  );
}

function EditDepot({ depot, onDone }: { depot: ApiDepot; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<DepotDraft>(depotDraft(depot));
  const [failure, setFailure] = useState<string | null>(null);
  const patch = depotPatch(depot, draft);

  const save = useMutation({
    mutationFn: () => api.patch<ApiDepot>(`/api/v1/warehouses/${depot.id}`, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['depots'] });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <form
      className="grid basis-full gap-3 sm:grid-cols-2 lg:grid-cols-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (patch) save.mutate();
      }}
    >
      <DepotFields draft={draft} set={(c) => setDraft({ ...draft, ...c })} withCode={false} />
      <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-4">
        <Button type="submit" size="sm" loading={save.isPending} disabled={!patch}>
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

/** Deactivating keeps the depot and its history; deleting is not offered here. */
function StatusButton({
  path,
  status,
  queryKey,
}: {
  path: string;
  status: 'active' | 'inactive';
  queryKey: readonly unknown[];
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<string | null>(null);
  const next = status === 'active' ? 'inactive' : 'active';
  const toggle = useMutation({
    mutationFn: () => api.patch(path, { status: next }),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey });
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

/* --------------------------------------------------------------- locations */

function LocationFields({
  draft,
  set,
  withCode,
}: {
  draft: LocationDraft;
  set: (change: Partial<LocationDraft>) => void;
  withCode: boolean;
}) {
  const { t } = useTranslation();
  const badCode = withCode && draft.code.trim() !== '' && !codeValid(draft.code);
  return (
    <>
      {withCode ? (
        <Field
          label={t('depots.location_code')}
          required
          error={badCode ? t('depots.code_wrong') : undefined}
        >
          <Input
            dir="ltr"
            value={draft.code}
            onChange={(e) => set({ code: e.target.value.toUpperCase() })}
          />
        </Field>
      ) : null}
      <Field label={t('depots.location_name')} required>
        <Input dir="auto" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </Field>
      <Field label={t('depots.location_type')}>
        <select
          className={SELECT}
          value={draft.type}
          onChange={(e) => set({ type: e.target.value as LocationType })}
        >
          {LOCATION_TYPES.map((type) => (
            <option key={type} value={type}>
              {t(`depots.type_${type}`)}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('depots.temperature')}>
        <select
          className={SELECT}
          value={draft.temperature}
          onChange={(e) => set({ temperature: e.target.value as TemperatureClass })}
        >
          {TEMPERATURE_CLASSES.map((value) => (
            <option key={value} value={value}>
              {t(`depots.temperature_${value}`)}
            </option>
          ))}
        </select>
      </Field>
      <label className="flex items-center gap-2 self-end pb-2 text-sm text-ink-700">
        <input
          type="checkbox"
          className="size-4 accent-brand-600"
          checked={draft.secure}
          onChange={(e) => set({ secure: e.target.checked })}
        />
        {t('depots.secure')}
      </label>
    </>
  );
}

function AddLocation({ depot }: { depot: ApiDepot }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<LocationDraft>(EMPTY_LOCATION);
  const [failure, setFailure] = useState<string | null>(null);
  const body = locationCreateBody(draft);

  const add = useMutation({
    mutationFn: () => api.post<ApiLocation>(`/api/v1/warehouses/${depot.id}/locations`, body),
    onSuccess: async () => {
      setFailure(null);
      setDraft(EMPTY_LOCATION);
      await queryClient.invalidateQueries({ queryKey: ['depot-locations', depot.id] });
      await queryClient.invalidateQueries({ queryKey: ['depots'] });
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <form
      className="grid gap-3 rounded-lg bg-ink-50 p-3 sm:grid-cols-2 lg:grid-cols-5"
      autoComplete="off"
      onSubmit={(event) => {
        event.preventDefault();
        if (body) add.mutate();
      }}
    >
      <LocationFields draft={draft} set={(c) => setDraft({ ...draft, ...c })} withCode />
      <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-5">
        <Button type="submit" size="sm" loading={add.isPending} disabled={!body}>
          <Plus className="size-3.5" aria-hidden />
          {t('depots.add_location')}
        </Button>
        <p className="text-xs text-ink-500">{t('depots.secure_hint')}</p>
        <Failure message={failure} />
      </div>
    </form>
  );
}

function EditLocation({ location, onDone }: { location: ApiLocation; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<LocationDraft>(locationDraft(location));
  const [failure, setFailure] = useState<string | null>(null);
  const patch = locationPatch(location, draft);

  const save = useMutation({
    mutationFn: () => api.patch<ApiLocation>(`/api/v1/locations/${location.id}`, patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ['depot-locations', location.warehouse_id],
      });
      onDone();
    },
    onError: (error) => setFailure(adminErrorMessage(error, t)),
  });

  return (
    <form
      className="grid basis-full gap-3 sm:grid-cols-2 lg:grid-cols-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (patch) save.mutate();
      }}
    >
      <LocationFields draft={draft} set={(c) => setDraft({ ...draft, ...c })} withCode={false} />
      <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-4">
        <Button type="submit" size="sm" loading={save.isPending} disabled={!patch}>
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

function DepotLocations({ depot, manage }: { depot: ApiDepot; manage: boolean }) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState<string | null>(null);
  const locations = useQuery({
    queryKey: ['depot-locations', depot.id],
    queryFn: () =>
      api.getAt<Page<ApiLocation>>(`/api/v1/warehouses/${depot.id}/locations`, {
        page: 1,
        page_size: PAGE_SIZE,
      }),
  });
  const items = orderLocations(locations.data?.items ?? []);

  return (
    <div className="basis-full space-y-3 border-t border-ink-100 pt-3">
      {manage ? <AddLocation depot={depot} /> : null}
      {locations.isPending ? (
        <p className="text-xs text-ink-400">{t('common.loading')}</p>
      ) : locations.isError ? (
        <Failure message={adminErrorMessage(locations.error, t)} />
      ) : items.length === 0 ? (
        <p className="text-xs text-ink-500">{t('depots.no_locations')}</p>
      ) : (
        <ul className="divide-y divide-ink-100 rounded-lg ring-1 ring-ink-100">
          {items.map((location) => (
            <li
              key={location.id}
              className={cn(
                'flex flex-wrap items-center justify-between gap-2 px-3 py-2',
                location.status !== 'active' && 'bg-ink-50/50 text-ink-500',
              )}
            >
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <span className="font-mono text-ink-900" dir="ltr">
                  {location.location_code}
                </span>
                <span dir="auto">{location.name}</span>
                <Badge>{t(`depots.type_${location.location_type}`)}</Badge>
                <Badge tone={location.temperature_class === 'ambient' ? 'neutral' : 'brand'}>
                  {t(`depots.temperature_${location.temperature_class}`)}
                </Badge>
                {location.secure ? (
                  <Badge tone="warn">
                    <Lock className="size-3" aria-hidden />
                    {t('depots.secure_short')}
                  </Badge>
                ) : null}
                {location.status !== 'active' ? <Badge>{t('admin.status_inactive')}</Badge> : null}
              </div>
              {manage ? (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setEditing(location.id)}>
                    {t('admin.edit')}
                  </Button>
                  <StatusButton
                    path={`/api/v1/locations/${location.id}`}
                    status={location.status}
                    queryKey={['depot-locations', depot.id]}
                  />
                </div>
              ) : null}
              {editing === location.id ? (
                <EditLocation location={location} onDone={() => setEditing(null)} />
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------- page */

export function DepotsPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'warehouses.manage');
  const [open, setOpen] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);

  const depots = useQuery({
    queryKey: ['depots'],
    queryFn: () =>
      api.getAt<Page<ApiDepot>>('/api/v1/warehouses', { page: 1, page_size: PAGE_SIZE }),
  });
  const items = orderDepots(depots.data?.items ?? []);

  return (
    <div className="space-y-4">
      {manage ? <AddDepot /> : null}
      <Card className="overflow-hidden">
        <CardHeader
          title={t('depots.list_title')}
          hint={t('depots.count', { count: depots.data?.total ?? 0 })}
        />
        {depots.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : depots.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={adminErrorMessage(depots.error, t)}
            onRetry={() => void depots.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : items.length === 0 ? (
          <EmptyState title={t('depots.none')} hint={manage ? t('depots.none_hint') : undefined} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((depot) => (
              <li
                key={depot.id}
                className={cn(
                  'flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs',
                  depot.status !== 'active' && 'bg-ink-50/50 text-ink-500',
                )}
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-ink-500" dir="ltr">
                      {depot.warehouse_code}
                    </span>
                    <span className="font-medium text-ink-900" dir="auto">
                      {depot.name}
                    </span>
                    {depot.status !== 'active' ? <Badge>{t('admin.status_inactive')}</Badge> : null}
                  </p>
                  <p className="text-ink-600" dir="auto">
                    {[depot.address, depot.city, depot.region_code].filter(Boolean).join(' · ') ||
                      t('depots.no_address')}
                  </p>
                </div>
                <div className="flex flex-wrap justify-end gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => setOpen(open === depot.id ? null : depot.id)}
                  >
                    {t('depots.locations_button', { count: depot.location_count })}
                  </Button>
                  {manage ? (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => setEditing(depot.id)}>
                        {t('admin.edit')}
                      </Button>
                      <StatusButton
                        path={`/api/v1/warehouses/${depot.id}`}
                        status={depot.status}
                        queryKey={['depots']}
                      />
                    </>
                  ) : null}
                </div>
                {editing === depot.id ? (
                  <EditDepot depot={depot} onDone={() => setEditing(null)} />
                ) : null}
                {open === depot.id ? <DepotLocations depot={depot} manage={manage} /> : null}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
