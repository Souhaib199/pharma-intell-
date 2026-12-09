import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  ClipboardCheck,
  FileCheck2,
  Lock,
  PackageCheck,
  Warehouse,
} from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { daysUntil, isoDate, qty } from '../../lib/format';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingBlock,
  type Tone,
} from '../../components/ui/primitives';
import { type ScanResult, ScannerInput } from '../../components/ui/ScannerInput';

type Batch = {
  id: string;
  product_code: string;
  product_name: string;
  batch_number: string;
  expiry_date: string;
  quantity: number;
  quality_status: string;
  inspection_status: string;
  inspection_count: number;
  certificate_count: number;
  supplier_name: string | null;
};

const STATUS_TONE: Record<string, Tone> = {
  quarantined: 'warn',
  under_review: 'brand',
  released: 'success',
  available: 'success',
  rejected: 'danger',
  blocked: 'danger',
  expired: 'danger',
};

/* ------------------------------------------------------------------ gates */

const GATES = [
  { id: 1, key: 'gate1', hint: 'gate1_hint', icon: FileCheck2 },
  { id: 2, key: 'gate2', hint: 'gate2_hint', icon: ClipboardCheck },
  { id: 3, key: 'gate3', hint: 'gate3_hint', icon: Warehouse },
] as const;

function GateStrip({ reached }: { reached: number }) {
  const { t } = useTranslation();
  return (
    <ol className="grid gap-2 sm:grid-cols-3">
      {GATES.map((gate) => {
        const Icon = gate.icon;
        const done = gate.id < reached;
        const current = gate.id === reached;
        return (
          <li key={gate.id}>
            <div
              className={cn(
                'flex h-full items-start gap-3 rounded-(--radius-card) p-3 ring-1',
                done && 'bg-accent-50 ring-accent-200',
                current && 'bg-white shadow-(--shadow-card) ring-brand-200',
                !done && !current && 'bg-white ring-ink-200',
              )}
            >
              <div
                className={cn(
                  'grid size-8 shrink-0 place-items-center rounded-lg',
                  done && 'bg-accent-600 text-white',
                  current && 'bg-brand-600 text-white',
                  !done && !current && 'bg-ink-100 text-ink-400',
                )}
              >
                <Icon className="size-4" aria-hidden />
              </div>
              <div className="min-w-0">
                <p
                  className={cn(
                    'text-[0.8125rem] font-semibold',
                    current ? 'text-brand-700' : 'text-ink-900',
                  )}
                >
                  {t(`receiving.${gate.key}`)}
                </p>
                <p className="mt-0.5 text-xs text-ink-500">{t(`receiving.${gate.hint}`)}</p>
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/* ---------------------------------------------------------------- summary */

function SummaryTiles({
  summary,
}: {
  summary: { quarantined: number; under_review: number; released: number; rejected: number };
}) {
  const { t } = useTranslation();
  const tiles = [
    { key: 'quarantined', value: summary.quarantined, tone: 'text-warn-700' },
    { key: 'under_review', value: summary.under_review, tone: 'text-brand-700' },
    { key: 'released', value: summary.released, tone: 'text-accent-700' },
    { key: 'rejected', value: summary.rejected, tone: 'text-danger-700' },
  ];
  return (
    <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
      {tiles.map((tile) => (
        <Card key={tile.key} className="px-3 py-2.5">
          <p className="text-[0.6875rem] font-medium text-ink-500">{t(`summary.${tile.key}`)}</p>
          <p className={cn('mt-0.5 text-2xl font-semibold tabular-nums', tile.tone)}>
            {qty(tile.value)}
          </p>
        </Card>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------- page */

export function ReceivingPage() {
  const { t } = useTranslation();
  const [lastScan, setLastScan] = useState<ScanResult | null>(null);

  const summaryQuery = useQuery({
    queryKey: ['quality', 'summary'],
    queryFn: () => api.get('/api/v1/quality/summary'),
  });

  const batchesQuery = useQuery({
    queryKey: ['quality', 'batches', lastScan?.batch ?? null],
    queryFn: () =>
      api.get('/api/v1/quality/batches', {
        page: 1,
        page_size: 25,
        search: lastScan?.batch ?? undefined,
      }),
  });

  const batches = useMemo(
    () => ((batchesQuery.data as { items?: Batch[] } | undefined)?.items ?? []) as Batch[],
    [batchesQuery.data],
  );

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-4">
      <GateStrip reached={2} />

      {summaryQuery.data ? (
        <SummaryTiles
          summary={
            summaryQuery.data as {
              quarantined: number;
              under_review: number;
              released: number;
              rejected: number;
            }
          }
        />
      ) : null}

      {/* Gate 3 scanner. Focus stays here: a warehouse user never clicks it. */}
      <Card className="p-3">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="lg:w-96">
            <ScannerInput onScan={setLastScan} placeholder={t('receiving.scan_placeholder')} />
          </div>
          {lastScan ? (
            <dl className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
              {lastScan.gtin ? (
                <div className="flex gap-1.5">
                  <dt className="text-ink-500">GTIN</dt>
                  <dd className="font-mono font-medium text-ink-900">{lastScan.gtin}</dd>
                </div>
              ) : null}
              {lastScan.batch ? (
                <div className="flex gap-1.5">
                  <dt className="text-ink-500">{t('receiving.batch')}</dt>
                  <dd className="font-mono font-medium text-ink-900">{lastScan.batch}</dd>
                </div>
              ) : null}
              {lastScan.expiry ? (
                <div className="flex gap-1.5">
                  <dt className="text-ink-500">{t('receiving.expiry')}</dt>
                  <dd className="font-mono font-medium text-ink-900">{lastScan.expiry}</dd>
                </div>
              ) : null}
              <Badge tone={lastScan.structured ? 'success' : 'neutral'}>
                {lastScan.structured ? 'GS1 DataMatrix' : 'barcode'}
              </Badge>
            </dl>
          ) : (
            <p className="text-xs text-ink-400">{t('receiving.gate3_hint')}</p>
          )}
        </div>
      </Card>

      <Card>
        <CardHeader
          title={t('receiving.gate2')}
          hint={t('receiving.blocked_notice')}
          action={
            <Badge tone="warn" className="gap-1">
              <Lock className="size-3" aria-hidden />
              {t('status.quarantined')}
            </Badge>
          }
        />

        {batchesQuery.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : batchesQuery.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={(batchesQuery.error as Error)?.message}
            onRetry={() => void batchesQuery.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : batches.length === 0 ? (
          <EmptyState title={t('common.empty_title')} hint={t('common.empty_hint')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[62rem] border-collapse text-[0.8125rem]">
              <thead>
                <tr className="border-b border-ink-100 text-start">
                  {[
                    'receiving.product',
                    'receiving.batch',
                    'receiving.expiry',
                    'receiving.quantity',
                    'receiving.supplier',
                    'receiving.status',
                    'receiving.certificates',
                  ].map((key) => (
                    <th
                      key={key}
                      scope="col"
                      className="px-3 py-2 text-start text-[0.6875rem] font-semibold tracking-wide text-ink-500 uppercase"
                    >
                      {t(key)}
                    </th>
                  ))}
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {batches.map((batch) => {
                  const left = daysUntil(batch.expiry_date);
                  const expiringSoon = left !== null && left <= 180;
                  const status = batch.quality_status?.toLowerCase?.() ?? 'quarantined';
                  return (
                    <tr
                      key={batch.id}
                      className="border-b border-ink-100 last:border-0 hover:bg-ink-50"
                    >
                      <td className="w-64 min-w-56 px-3 py-2">
                        <bdi className="block font-medium text-ink-900">{batch.product_name}</bdi>
                        <bdi className="block font-mono text-[0.6875rem] text-ink-400">
                          {batch.product_code}
                        </bdi>
                      </td>
                      <td className="px-3 py-2 font-mono whitespace-nowrap text-ink-700">
                        <bdi>{batch.batch_number}</bdi>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <bdi className="block font-mono text-ink-700">
                          {isoDate(batch.expiry_date)}
                        </bdi>
                        {left !== null ? (
                          <bdi
                            className={cn(
                              'mt-0.5 block text-[0.6875rem]',
                              left < 0
                                ? 'font-medium text-danger-700'
                                : expiringSoon
                                  ? 'font-medium text-warn-700'
                                  : 'text-ink-400',
                            )}
                          >
                            {left < 0
                              ? t('receiving.expired')
                              : t('receiving.days_left', { count: left })}
                          </bdi>
                        ) : null}
                      </td>
                      <td className="px-3 py-2 tabular-nums whitespace-nowrap text-ink-700">
                        {qty(batch.quantity)}
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap text-ink-600">
                        <bdi>{batch.supplier_name ?? '—'}</bdi>
                      </td>
                      <td className="px-3 py-2">
                        <Badge tone={STATUS_TONE[status] ?? 'neutral'}>
                          {t(`status.${status}`, { defaultValue: status })}
                        </Badge>
                      </td>
                      <td className="px-3 py-2">
                        {batch.certificate_count > 0 ? (
                          <span className="inline-flex items-center gap-1 text-accent-700">
                            <FileCheck2 className="size-3.5" aria-hidden />
                            {batch.certificate_count}
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-warn-700">
                            <AlertTriangle className="size-3.5" aria-hidden />0
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex justify-end gap-1.5">
                          <Button size="sm" variant="secondary" className="whitespace-nowrap">
                            {t('receiving.start_review')}
                          </Button>
                          <Button
                            size="sm"
                            variant="success"
                            className="whitespace-nowrap"
                            disabled={batch.certificate_count === 0}
                            title={
                              batch.certificate_count === 0
                                ? t('receiving.blocked_notice')
                                : undefined
                            }
                          >
                            <PackageCheck className="size-3.5" aria-hidden />
                            {t('receiving.release')}
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
