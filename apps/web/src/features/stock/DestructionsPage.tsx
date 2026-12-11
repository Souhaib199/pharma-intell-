import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Flame } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { dateTime, isoDate, money, qty } from '../../lib/format';
import { Combobox, type ComboOption } from '../../components/ui/Combobox';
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
import {
  type ApiDestruction,
  type Destruction,
  type DestructionReason,
  type DestructionStatus,
  REASONS,
  nextStep,
  orderDestructions,
  requestReady,
  toDestruction,
} from './destruction-data';
import { parseWholeNumber } from './stock-data';

const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

const STATUS_TONE: Record<DestructionStatus, Tone> = {
  requested: 'warn',
  approved: 'brand',
  destroyed: 'neutral',
  cancelled: 'neutral',
};

type StockOption = ComboOption & { locationId: string; batchId: string };

type ApiStockRow = {
  location_id: string;
  batch_id: string;
  product_name: string;
  batch_number: string;
  warehouse_code: string;
  location_code: string;
  quantity: number;
  expiry_date: string;
};

async function searchStock(query: string): Promise<StockOption[]> {
  const page = await api.getAt<{ items: ApiStockRow[] }>('/api/v1/inventory', {
    search: query.trim() || undefined,
    page_size: 20,
  });
  return page.items
    .filter((row) => row.quantity > 0)
    .map((row) => ({
      value: `${row.location_id}|${row.batch_id}`,
      label: `${row.product_name} · ${row.batch_number}`,
      hint: `${row.warehouse_code}/${row.location_code} · ${row.quantity} · ${row.expiry_date}`,
      locationId: row.location_id,
      batchId: row.batch_id,
    }));
}

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ['destructions'] });
}

/**
 * Ask for stock to be destroyed. The server decides whether this stock may
 * go: an expired or rejected lot, or stock already set apart in quarantine
 * or returns. Anything else comes back with the reason.
 */
function RequestForm() {
  const { t } = useTranslation();
  const invalidate = useInvalidate();
  const [stock, setStock] = useState<StockOption | null>(null);
  const [quantity, setQuantity] = useState('');
  const [reason, setReason] = useState<DestructionReason | ''>('');
  const [notes, setNotes] = useState('');
  const [failure, setFailure] = useState<string | null>(null);
  const parsed = parseWholeNumber(quantity);
  const ready = requestReady({ stockPicked: stock !== null, quantity: parsed, reason, notes });

  const send = useMutation({
    mutationFn: () =>
      api.post('/api/v1/inventory/destructions', {
        location_id: stock?.locationId,
        batch_id: stock?.batchId,
        quantity: parsed,
        reason,
        notes: notes.trim() || null,
      }),
    onSuccess: async () => {
      setFailure(null);
      setStock(null);
      setQuantity('');
      setReason('');
      setNotes('');
      await invalidate();
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('destruction.request_title')} hint={t('destruction.request_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) send.mutate();
        }}
      >
        <div className="sm:col-span-2">
          <Field label={t('destruction.stock')} required>
            <Combobox
              value={stock}
              onChange={(option) => setStock(option as StockOption | null)}
              onSearch={searchStock}
              placeholder={t('common.search')}
              emptyLabel={t('common.empty_title')}
            />
          </Field>
        </div>
        <Field
          label={t('destruction.quantity')}
          required
          error={parsed === 'invalid' ? t('stock.whole_number') : undefined}
        >
          <Input
            inputMode="numeric"
            dir="ltr"
            className="tabular-nums"
            value={quantity}
            onChange={(event) => setQuantity(event.target.value)}
          />
        </Field>
        <Field label={t('destruction.reason')} required>
          <select
            className={SELECT}
            value={reason}
            onChange={(event) => setReason(event.target.value as DestructionReason | '')}
          >
            <option value="">{t('stock.choose')}</option>
            {REASONS.map((value) => (
              <option key={value} value={value}>
                {t(`destruction.reason_${value}`)}
              </option>
            ))}
          </select>
        </Field>
        <div className="sm:col-span-2 lg:col-span-4">
          <Field label={t('destruction.notes')} required={reason === 'other'}>
            <Input value={notes} dir="auto" onChange={(event) => setNotes(event.target.value)} />
          </Field>
        </div>
        <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={send.isPending} disabled={!ready}>
            {t('destruction.send_request')}
          </Button>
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

/** What can be done to one request now, by this person. */
function RowActions({ item }: { item: Destruction }) {
  const { t } = useTranslation();
  const session = useSession();
  const invalidate = useInvalidate();
  const [mode, setMode] = useState<'idle' | 'record' | 'cancel'>('idle');
  const [date, setDate] = useState('');
  const [certificate, setCertificate] = useState('');
  const [carrier, setCarrier] = useState('');
  const [why, setWhy] = useState('');
  const [failure, setFailure] = useState<string | null>(null);

  const act = useMutation({
    mutationFn: (step: 'approve' | 'destroyed' | 'cancel') => {
      const base = `/api/v1/inventory/destructions/${item.id}`;
      if (step === 'approve') return api.post(`${base}/approve`);
      if (step === 'destroyed') {
        return api.post(`${base}/destroyed`, {
          destruction_date: date,
          certificate_reference: certificate.trim(),
          carried_out_by: carrier.trim() || null,
        });
      }
      return api.post(`${base}/cancel`, { reason: why.trim() });
    },
    onSuccess: async () => {
      setFailure(null);
      setMode('idle');
      await invalidate();
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  const step = nextStep(item.status);
  if (!step) return null;

  return (
    <div className="space-y-2">
      {mode === 'idle' ? (
        <div className="flex flex-wrap justify-end gap-2">
          {step === 'approve' && can(session, 'quality.release') ? (
            <Button size="sm" loading={act.isPending} onClick={() => act.mutate('approve')}>
              {t('destruction.approve')}
            </Button>
          ) : null}
          {step === 'record' && can(session, 'inventory.adjust') ? (
            <Button size="sm" variant="success" onClick={() => setMode('record')}>
              {t('destruction.record')}
            </Button>
          ) : null}
          {can(session, 'inventory.adjust') ? (
            <Button size="sm" variant="ghost" onClick={() => setMode('cancel')}>
              {t('common.cancel')}
            </Button>
          ) : null}
        </div>
      ) : null}

      {mode === 'record' ? (
        <form
          className="grid gap-2 text-start sm:grid-cols-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (date && certificate.trim()) act.mutate('destroyed');
          }}
        >
          <Field label={t('destruction.date')} required>
            <Input
              type="date"
              dir="ltr"
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </Field>
          <Field label={t('destruction.certificate')} required>
            <Input
              dir="auto"
              value={certificate}
              onChange={(event) => setCertificate(event.target.value)}
            />
          </Field>
          <Field label={t('destruction.carried_out_by')}>
            <Input
              dir="auto"
              value={carrier}
              onChange={(event) => setCarrier(event.target.value)}
            />
          </Field>
          <div className="flex gap-2 sm:col-span-3">
            <Button
              type="submit"
              size="sm"
              variant="success"
              loading={act.isPending}
              disabled={!date || !certificate.trim()}
            >
              {t('common.confirm')}
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setMode('idle')}>
              {t('common.cancel')}
            </Button>
          </div>
        </form>
      ) : null}

      {mode === 'cancel' ? (
        <form
          className="flex flex-wrap items-end gap-2 text-start"
          onSubmit={(event) => {
            event.preventDefault();
            if (why.trim()) act.mutate('cancel');
          }}
        >
          <div className="min-w-48 flex-1">
            <Field label={t('destruction.cancel_reason')} required>
              <Input dir="auto" value={why} onChange={(event) => setWhy(event.target.value)} />
            </Field>
          </div>
          <Button
            type="submit"
            size="sm"
            variant="danger"
            loading={act.isPending}
            disabled={!why.trim()}
          >
            {t('destruction.cancel_request')}
          </Button>
          <Button type="button" size="sm" variant="ghost" onClick={() => setMode('idle')}>
            {t('common.cancel')}
          </Button>
        </form>
      ) : null}

      {failure ? (
        <p role="alert" dir="auto" className="text-xs text-danger-700">
          {failure}
        </p>
      ) : null}
    </div>
  );
}

export function DestructionsPage() {
  const { t } = useTranslation();
  const session = useSession();
  const list = useQuery({
    queryKey: ['destructions'],
    queryFn: async () =>
      orderDestructions(
        ((await api.getAt<ApiDestruction[]>('/api/v1/inventory/destructions')) ?? []).map(
          toDestruction,
        ),
      ),
  });

  const items = list.data ?? [];
  const open = items.filter((item) => nextStep(item.status)).length;

  return (
    <div className="space-y-4">
      {can(session, 'inventory.adjust') ? <RequestForm /> : null}
      <Card className="overflow-hidden">
        <CardHeader
          title={t('destruction.list_title')}
          hint={open > 0 ? t('destruction.open_count', { count: open }) : undefined}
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
          <EmptyState title={t('destruction.none')} />
        ) : (
          <ul className="divide-y divide-ink-100">
            {items.map((item) => (
              <li
                key={item.id}
                className={cn(
                  'grid gap-3 px-4 py-3 text-xs lg:grid-cols-[1fr_auto]',
                  !nextStep(item.status) && 'bg-ink-50/50',
                )}
              >
                <div className="min-w-0 space-y-1">
                  <p className="flex flex-wrap items-center gap-2">
                    <Flame className="size-3.5 text-ink-400" aria-hidden />
                    <span className="font-medium text-ink-900" dir="auto">
                      {item.productName}
                    </span>
                    <span className="text-ink-500" dir="ltr">
                      {item.batchNumber}
                    </span>
                    <Badge tone={STATUS_TONE[item.status]}>
                      {t(`destruction.status_${item.status}`)}
                    </Badge>
                  </p>
                  <p className="text-ink-600">
                    <bdi className="font-semibold tabular-nums">{qty(item.quantity)}</bdi> ·{' '}
                    <span dir="ltr">
                      {item.warehouseCode}/{item.locationCode}
                    </span>{' '}
                    · {t(`destruction.reason_${item.reason}`)} · {t('destruction.expires')}{' '}
                    <bdi>{isoDate(item.expiryDate)}</bdi>
                  </p>
                  {item.notes ? (
                    <p className="text-ink-500" dir="auto">
                      {item.notes}
                    </p>
                  ) : null}
                  <p className="text-[0.6875rem] text-ink-400">
                    {t('destruction.requested_on')} <bdi>{dateTime(item.requestedAt)}</bdi>
                    {item.status === 'destroyed' && item.destructionDate ? (
                      <>
                        {' '}
                        · {t('destruction.destroyed_on')} <bdi>{isoDate(item.destructionDate)}</bdi>{' '}
                        · <span dir="auto">{item.certificateReference}</span>
                        {item.writtenOffValue !== null ? (
                          <>
                            {' '}
                            · {t('destruction.written_off')}{' '}
                            <bdi>{money(item.writtenOffValue)}</bdi>
                          </>
                        ) : null}
                      </>
                    ) : null}
                  </p>
                </div>
                <RowActions item={item} />
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
