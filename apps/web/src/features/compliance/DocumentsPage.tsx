import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileText, Paperclip, RotateCw } from 'lucide-react';

import { api, apiUrl } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { isoDate } from '../../lib/format';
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
import { signInErrorMessage } from '../auth/errors';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { useDepots } from '../stock/lookups';
import {
  type ApiRegulatoryDocument,
  DOCUMENT_TYPES,
  type DocumentDraft,
  EMPTY_DRAFT,
  type RegulatoryDocument,
  type Standing,
  draftBody,
  draftFrom,
  orderDocuments,
  toDocument,
} from './documents-data';

const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

const STANDING_TONE: Record<Standing, Tone> = { ok: 'success', due: 'warn', expired: 'danger' };

/** Create, correct or renew. Renewing keeps the old paper, marked as replaced. */
type Mode = { kind: 'create' } | { kind: 'edit' | 'renew'; item: RegulatoryDocument };

function DocumentForm({ mode, onDone }: { mode: Mode; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const depots = useDepots();
  const [draft, setDraft] = useState<DocumentDraft>(() => {
    if (mode.kind === 'create') return EMPTY_DRAFT;
    const from = draftFrom(mode.item);
    // A renewal is a new paper: same kind and title, new dates and number.
    return mode.kind === 'renew' ? { ...from, reference: '', issuedOn: '', expiresOn: '' } : from;
  });
  const [failure, setFailure] = useState<string | null>(null);
  const body = draftBody(draft);
  const set = (patch: Partial<DocumentDraft>) => setDraft({ ...draft, ...patch });

  const save = useMutation({
    mutationFn: () => {
      if (mode.kind === 'edit') {
        return api.put(`/api/v1/compliance/documents/${mode.item.id}`, body);
      }
      return api.post('/api/v1/compliance/documents', {
        ...body,
        replaces_id: mode.kind === 'renew' ? mode.item.id : null,
      });
    },
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['compliance-documents'] });
      onDone();
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  const title =
    mode.kind === 'create'
      ? t('documents.add_title')
      : mode.kind === 'edit'
        ? t('documents.edit_title')
        : t('documents.renew_title', { title: mode.item.title });

  return (
    <Card>
      <CardHeader title={title} hint={t('documents.form_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (body) save.mutate();
        }}
      >
        <Field label={t('documents.type')} required>
          <select
            className={SELECT}
            value={draft.type}
            onChange={(event) => set({ type: event.target.value as DocumentDraft['type'] })}
          >
            <option value="">{t('stock.choose')}</option>
            {DOCUMENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`documents.type_${type}`)}
              </option>
            ))}
          </select>
        </Field>
        <div className="lg:col-span-2">
          <Field label={t('documents.title_field')} required>
            <Input
              dir="auto"
              value={draft.title}
              onChange={(e) => set({ title: e.target.value })}
            />
          </Field>
        </div>
        <Field label={t('documents.reference')}>
          <Input
            dir="auto"
            value={draft.reference}
            onChange={(e) => set({ reference: e.target.value })}
          />
        </Field>
        <Field label={t('documents.issued_on')}>
          <Input
            type="date"
            dir="ltr"
            value={draft.issuedOn}
            onChange={(e) => set({ issuedOn: e.target.value })}
          />
        </Field>
        <Field
          label={t('documents.expires_on')}
          required
          error={
            draft.issuedOn && draft.expiresOn && draft.issuedOn > draft.expiresOn
              ? t('documents.dates_wrong')
              : undefined
          }
        >
          <Input
            type="date"
            dir="ltr"
            value={draft.expiresOn}
            onChange={(e) => set({ expiresOn: e.target.value })}
          />
        </Field>
        <Field label={t('documents.notice_days')} required>
          <Input
            inputMode="numeric"
            dir="ltr"
            className="tabular-nums"
            value={draft.noticeDays}
            placeholder={t('documents.notice_placeholder')}
            onChange={(e) => set({ noticeDays: e.target.value })}
          />
        </Field>
        <Field label={t('documents.depot')}>
          <select
            className={SELECT}
            value={draft.warehouseId}
            onChange={(e) => set({ warehouseId: e.target.value })}
          >
            <option value="">{t('documents.whole_house')}</option>
            {(depots.data ?? []).map((depot) => (
              <option key={depot.id} value={depot.id}>
                {depot.code} · {depot.name}
              </option>
            ))}
          </select>
        </Field>
        <div className="sm:col-span-2 lg:col-span-4">
          <Field label={t('documents.notes')}>
            <Input
              dir="auto"
              value={draft.notes}
              onChange={(e) => set({ notes: e.target.value })}
            />
          </Field>
        </div>
        <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={save.isPending} disabled={!body}>
            {t('common.save')}
          </Button>
          {mode.kind !== 'create' ? (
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

/** Attach the scanned paper, or replace the one attached. */
function AttachFile({ item }: { item: RegulatoryDocument }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append('document', file);
      return api.upload(`/api/v1/compliance/documents/${item.id}/file`, form);
    },
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['compliance-documents'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <>
      <input
        ref={input}
        type="file"
        accept="application/pdf,image/jpeg,image/png"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) upload.mutate(file);
          event.target.value = '';
        }}
      />
      <Button
        size="sm"
        variant="secondary"
        loading={upload.isPending}
        onClick={() => input.current?.click()}
      >
        <Paperclip className="size-3.5" aria-hidden />
        {item.hasFile ? t('documents.replace_file') : t('documents.attach_file')}
      </Button>
      {failure ? (
        <p role="alert" dir="auto" className="basis-full text-end text-xs text-danger-700">
          {failure}
        </p>
      ) : null}
    </>
  );
}

function WithdrawForm({ item, onDone }: { item: RegulatoryDocument; onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState('');
  const withdraw = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/compliance/documents/${item.id}/withdraw`, { reason: reason.trim() }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['compliance-documents'] });
      onDone();
    },
  });
  return (
    <form
      className="flex basis-full flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (reason.trim()) withdraw.mutate();
      }}
    >
      <div className="min-w-48 flex-1">
        <Field label={t('documents.withdraw_reason')} required>
          <Input dir="auto" value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
      </div>
      <Button
        type="submit"
        size="sm"
        variant="danger"
        loading={withdraw.isPending}
        disabled={!reason.trim()}
      >
        {t('documents.withdraw')}
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={onDone}>
        {t('common.cancel')}
      </Button>
    </form>
  );
}

export function DocumentsPage() {
  const { t } = useTranslation();
  const session = useSession();
  const manage = can(session, 'tenant.manage');
  const [mode, setMode] = useState<Mode>({ kind: 'create' });
  const [withdrawing, setWithdrawing] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ['compliance-documents'],
    queryFn: async () =>
      orderDocuments(
        ((await api.getAt<ApiRegulatoryDocument[]>('/api/v1/compliance/documents')) ?? []).map(
          toDocument,
        ),
      ),
  });
  const items = list.data ?? [];
  const attention = items.filter((item) => item.standing && item.standing !== 'ok').length;

  return (
    <div className="space-y-4">
      {manage ? (
        <DocumentForm
          key={mode.kind === 'create' ? 'create' : `${mode.kind}-${mode.item.id}`}
          mode={mode}
          onDone={() => setMode({ kind: 'create' })}
        />
      ) : null}
      <Card className="overflow-hidden">
        <CardHeader
          title={t('documents.list_title')}
          hint={attention > 0 ? t('documents.attention_count', { count: attention }) : undefined}
        />
        {list.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : list.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={signInErrorMessage(list.error, t)}
            onRetry={() => void list.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : items.length === 0 ? (
          <EmptyState title={t('documents.none')} hint={t('documents.none_hint')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((item) => (
              <li
                key={item.id}
                className={cn(
                  'flex flex-wrap items-start justify-between gap-3 px-4 py-3 text-xs',
                  item.status !== 'current' && 'bg-ink-50/50 text-ink-500',
                )}
              >
                <div className="min-w-0 space-y-1">
                  <p className="flex flex-wrap items-center gap-2">
                    <FileText className="size-3.5 text-ink-400" aria-hidden />
                    <span className="font-medium text-ink-900" dir="auto">
                      {item.title}
                    </span>
                    <span className="text-ink-500">{t(`documents.type_${item.type}`)}</span>
                    {item.standing ? (
                      <Badge tone={STANDING_TONE[item.standing]}>
                        {t(`documents.standing_${item.standing}`)}
                      </Badge>
                    ) : (
                      <Badge>{t(`documents.status_${item.status}`)}</Badge>
                    )}
                  </p>
                  <p className="text-ink-600">
                    {t('documents.expires_on')} <bdi>{isoDate(item.expiresOn)}</bdi>
                    {item.status === 'current' ? (
                      <>
                        {' '}
                        ·{' '}
                        {item.daysLeft >= 0
                          ? t('stock.days_left', { count: item.daysLeft })
                          : t('documents.days_ago', { count: -item.daysLeft })}
                      </>
                    ) : null}
                    {' · '}
                    {t('documents.notice', { count: item.noticeDays })}
                    {item.reference ? (
                      <>
                        {' · '}
                        <span dir="auto">{item.reference}</span>
                      </>
                    ) : null}
                    {' · '}
                    <span dir="ltr">{item.warehouseCode ?? t('documents.whole_house')}</span>
                  </p>
                  {item.hasFile ? (
                    <a
                      href={apiUrl(`/api/v1/compliance/documents/${item.id}/file`)}
                      className="inline-flex items-center gap-1 text-brand-700 hover:underline"
                      dir="auto"
                    >
                      <Paperclip className="size-3" aria-hidden />
                      {item.filename ?? t('documents.open_file')}
                    </a>
                  ) : item.status === 'current' ? (
                    <p className="text-[0.6875rem] text-ink-400">{t('documents.no_file')}</p>
                  ) : null}
                </div>
                {manage && item.status === 'current' ? (
                  <div className="flex flex-wrap justify-end gap-2">
                    <AttachFile item={item} />
                    <Button size="sm" onClick={() => setMode({ kind: 'renew', item })}>
                      <RotateCw className="size-3.5" aria-hidden />
                      {t('documents.renew')}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => setMode({ kind: 'edit', item })}
                    >
                      {t('documents.edit')}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setWithdrawing(item.id)}>
                      {t('documents.withdraw')}
                    </Button>
                    {withdrawing === item.id ? (
                      <WithdrawForm item={item} onDone={() => setWithdrawing(null)} />
                    ) : null}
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
