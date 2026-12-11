import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Check,
  FileCheck2,
  FlaskConical,
  Loader2,
  Snowflake,
  TriangleAlert,
  Upload,
  X,
} from 'lucide-react';

import { cn } from '../../lib/cn';
import { qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import { AddInspection, InspectionResult, UploadCertificate } from './QualityForms';
import { type ApiBatchDetail, type ApiBatchSummary, toQueueRow, toReviewBatch } from './adapters';
import {
  OPEN_STATUSES,
  type Inspection,
  type ReleaseBlocker,
  type ReviewBatch,
  daysWaiting,
  hasFailedInspection,
  releaseBlockers,
  releaseOutcome,
  sortQueue,
} from './review-data';

const BLOCKER_KEY: Record<ReleaseBlocker, string> = {
  not_under_review: 'quality.blocked_not_under_review',
  identity_unconfirmed: 'quality.blocked_identity_unconfirmed',
  inspection_pending: 'quality.blocked_inspection_pending',
  inspection_failed: 'quality.blocked_inspection_failed',
  no_certificate: 'quality.blocked_no_certificate',
};

const INSPECTION_DOT: Record<Inspection['status'], string> = {
  pending: 'bg-ink-300',
  passed: 'bg-accent-500',
  failed: 'bg-sev-critical',
};

function QueueRow({
  batch,
  now,
  selected,
  onSelect,
}: {
  batch: ReviewBatch;
  now: number;
  selected: boolean;
  onSelect: () => void;
}) {
  const { t } = useTranslation();
  const failed = hasFailedInspection(batch);
  const days = daysWaiting(batch, now);
  return (
    <li className="relative">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={cn(
          'w-full py-2.5 ps-5 pe-3 text-start transition-colors',
          selected ? 'bg-brand-50' : 'hover:bg-ink-50',
        )}
      >
        <span
          className={cn(
            'absolute inset-y-0 start-0 w-[3px]',
            failed ? 'bg-sev-critical' : days >= 5 ? 'bg-warn-500' : 'bg-ink-200',
          )}
          aria-hidden
        />
        <span className="flex items-baseline gap-2.5">
          <span className="code shrink-0 text-[0.6875rem] text-ink-400">
            <bdi>{batch.batchNumber}</bdi>
          </span>
          <span dir="auto" className="min-w-0 flex-1 truncate text-sm font-medium text-ink-900">
            {batch.productName}
          </span>
          {batch.storageClass === 'refrigerated' ? (
            <Snowflake className="size-3.5 shrink-0 text-brand-500" aria-hidden />
          ) : null}
        </span>
        <span className="mt-0.5 flex items-center gap-3 text-[0.6875rem] text-ink-400">
          <span className="tabular-nums">
            <bdi>{qty(batch.quantity)}</bdi>
          </span>
          <span className={cn('tabular-nums', days >= 5 && 'font-medium text-warn-700')}>
            <bdi>
              {t('quality.waiting_days')} {days} {t('common.unit_day')}
            </bdi>
          </span>
          {failed ? (
            <span className="font-medium text-sev-critical">{t('quality.test_cold_chain')}</span>
          ) : null}
        </span>
      </button>
    </li>
  );
}

/** What the reader took off the invoice, for checking against the carton. */
function Declared({ batch }: { batch: ReviewBatch }) {
  const { t } = useTranslation();
  const rows: [string, string, string][] = [
    ['quality.test_identity', batch.declared.productName, 'productName'],
    ['accounting.col_batch', batch.declared.batchNumber, 'batchNumber'],
    ['accounting.col_expiry', batch.declared.expiryDate, 'expiryDate'],
    ['accounting.col_qty', String(batch.declared.quantity), 'quantity'],
    ['accounting.supplier', batch.declared.supplier, 'supplier'],
  ];
  return (
    <dl className="divide-y divide-ink-100">
      {rows.map(([label, value, key]) => {
        const doubtful = batch.declared.doubtful.includes(key);
        return (
          <div key={key} className="flex items-baseline gap-3 py-2">
            <dt className="w-28 shrink-0 text-[0.6875rem] text-ink-500">{t(label)}</dt>
            <dd className="min-w-0 flex-1">
              <span
                dir="auto"
                className={cn(
                  'block truncate text-xs',
                  doubtful ? 'font-medium text-warn-700' : 'text-ink-900',
                )}
              >
                {value}
              </span>
              {/* The fields the reader was unsure of are where to look
                  first, so the screen says so rather than leaving the
                  pharmacist to check all five equally. */}
              {doubtful ? (
                <span className="mt-0.5 block text-[0.625rem] text-warn-700">
                  {t('quality.identity_doubtful')}
                </span>
              ) : null}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

export function QualityReviewPage() {
  const { t } = useTranslation();
  const now = useMemo(() => Date.now(), []);
  const queryClient = useQueryClient();
  const session = useSession();
  // Release is the pharmacist's; recording tests and papers is anyone in
  // quality, which the server checks again on every call.
  const manage = can(session, 'quality.manage');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [adding, setAdding] = useState<'inspection' | 'certificate' | null>(null);

  // Two queries rather than one: the endpoint filters on a single status,
  // and fetching unfiltered would let a page of released lots crowd the
  // ones actually waiting off the first page.
  const queues = useQueries({
    queries: OPEN_STATUSES.map((status) => ({
      queryKey: ['quality', 'batches', status] as const,
      queryFn: () =>
        api.get('/api/v1/quality/batches', { page: 1, page_size: 50, quality_status: status }),
    })),
  });

  const loadingQueue = queues.some((query) => query.isPending);
  const queueError = queues.find((query) => query.error)?.error ?? null;

  const queue = useMemo(() => {
    const rows = queues.flatMap(
      (query) => (query.data as { items?: ApiBatchSummary[] } | undefined)?.items ?? [],
    );
    return sortQueue(
      rows.map((row) => toQueueRow(row)),
      now,
    );
  }, [queues, now]);

  // The selection follows the queue: on first load, and whenever the lot in
  // hand leaves it — released, rejected, or claimed by someone else.
  const selected = queue.find((item) => item.id === selectedId) ?? queue[0] ?? null;

  const detailQuery = useQuery({
    queryKey: ['quality', 'batch', selected?.id],
    queryFn: () => api.getAt<ApiBatchDetail>(`/api/v1/quality/batches/${selected!.id}`),
    enabled: Boolean(selected),
  });

  /** Refresh everything a decision touches: the queue, the lot, the tiles. */
  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ['quality'] });
  }

  const act = useMutation({
    mutationFn: (verb: 'review' | 'release' | 'reject') =>
      api.post(`/api/v1/quality/batches/${selected!.id}/${verb}`),
    onSuccess: async (_data, verb) => {
      setFailure(null);
      // A decided lot leaves the queue, so the confirmation must not carry
      // over to whichever lot slides into its place.
      if (verb !== 'review') {
        setSelectedId(null);
        setConfirmed(false);
        setAdding(null);
      }
      await refresh();
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  if (loadingQueue) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  if (queueError) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
        <p dir="auto" className="mt-1 text-xs text-ink-500">
          {signInErrorMessage(queueError, t)}
        </p>
      </div>
    );
  }

  // The detail carries the inspections, certificates and placements; the
  // queue row carries none of them, and reading an unloaded lot as one with
  // no certificate would offer a release that must not be offered.
  const detail = detailQuery.data;
  const batch = detail && selected && detail.id === selected.id ? toReviewBatch(detail) : null;
  const blockers = batch ? releaseBlockers(batch, confirmed) : [];
  const outcome = batch ? releaseOutcome(batch) : null;

  if (!selected) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm text-ink-500">{t('quality.empty_queue')}</p>
      </div>
    );
  }

  if (!batch) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  const busy = act.isPending;

  return (
    <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
      <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
        <header className="flex items-center justify-between border-b border-ink-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-ink-900">{t('quality.queue')}</h2>
          <span className="text-xs text-ink-400 tabular-nums">
            <bdi>{qty(queue.length)}</bdi>
          </span>
        </header>
        <ul className="divide-y divide-ink-100">
          {queue.map((item) => (
            <QueueRow
              key={item.id}
              batch={item}
              now={now}
              selected={item.id === batch.id}
              onSelect={() => {
                setSelectedId(item.id);
                // Confirmation belongs to one lot. Carrying it across would
                // let a pharmacist sign for a carton they never looked at.
                setConfirmed(false);
                setAdding(null);
              }}
            />
          ))}
        </ul>
      </section>

      <div className="space-y-4">
        <section className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="code text-[0.6875rem] text-ink-400">
                <bdi>{batch.batchNumber}</bdi>
              </p>
              <h2 dir="auto" className="mt-0.5 text-base font-semibold text-ink-900">
                {batch.productName}
              </h2>
            </div>
            {batch.status === 'quarantined' ? (
              <Button
                size="sm"
                variant="primary"
                className="shrink-0 whitespace-nowrap"
                disabled={busy}
                onClick={() => act.mutate('review')}
              >
                {t('quality.start_review')}
              </Button>
            ) : null}
          </div>

          <h3 className="mt-5 mb-1 text-xs font-semibold text-ink-900">{t('quality.declared')}</h3>
          <Declared batch={batch} />

          <label
            className={cn(
              'mt-3 flex cursor-pointer items-start gap-2.5 rounded-lg px-3 py-2.5 transition-colors',
              confirmed ? 'bg-accent-50 ring-1 ring-accent-200' : 'bg-ink-50 hover:bg-ink-100',
            )}
          >
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
              className="mt-0.5 size-4 shrink-0 accent-accent-600"
            />
            <span className="text-xs text-ink-700">{t('quality.confirm_identity')}</span>
          </label>
        </section>

        <div className="grid gap-4 xl:grid-cols-2">
          <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
            <header className="flex items-center justify-between border-b border-ink-100 px-5 py-3">
              <h3 className="flex items-center gap-2 text-xs font-semibold text-ink-900">
                <FlaskConical className="size-3.5 text-ink-400" aria-hidden />
                {t('quality.inspections')}
              </h3>
              {manage ? (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  disabled={batch.status !== 'under_review'}
                  title={batch.status !== 'under_review' ? t('quality.review_first') : undefined}
                  onClick={() => setAdding(adding === 'inspection' ? null : 'inspection')}
                >
                  {t('quality.add_inspection')}
                </Button>
              ) : null}
            </header>
            {adding === 'inspection' && batch.status === 'under_review' ? (
              <AddInspection
                batchId={batch.id}
                onCancel={() => setAdding(null)}
                onDone={async () => {
                  setAdding(null);
                  await refresh();
                }}
              />
            ) : null}
            {batch.inspections.length === 0 ? (
              <p className="px-5 py-6 text-center text-xs text-ink-400">
                {t('quality.blocked_inspection_pending')}
              </p>
            ) : (
              <ul className="divide-y divide-ink-100">
                {batch.inspections.map((item) => (
                  <li key={item.id} className="flex items-start gap-3 px-5 py-2.5">
                    <span
                      className={cn(
                        'mt-1.5 size-2 shrink-0 rounded-full',
                        INSPECTION_DOT[item.status],
                      )}
                      aria-hidden
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-medium text-ink-900">
                        {t(`quality.test_${item.testType}`)}
                      </p>
                      {item.resultSummary ? (
                        <p
                          dir="auto"
                          className={cn(
                            'mt-0.5 text-[0.6875rem]',
                            item.status === 'failed' ? 'text-sev-critical' : 'text-ink-500',
                          )}
                        >
                          {item.resultSummary}
                        </p>
                      ) : null}
                      {item.laboratoryReference ? (
                        <p className="code mt-0.5 text-[0.625rem] text-ink-400">
                          <bdi>{item.laboratoryReference}</bdi>
                        </p>
                      ) : null}
                      {manage && item.status === 'pending' ? (
                        <InspectionResult inspectionId={item.id} onDone={refresh} />
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
            <header className="flex items-center justify-between border-b border-ink-100 px-5 py-3">
              <h3 className="flex items-center gap-2 text-xs font-semibold text-ink-900">
                <FileCheck2 className="size-3.5 text-ink-400" aria-hidden />
                {t('quality.certificates')}
              </h3>
              {manage ? (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setAdding(adding === 'certificate' ? null : 'certificate')}
                >
                  <Upload className="size-3.5" aria-hidden />
                  {t('quality.upload_certificate')}
                </Button>
              ) : null}
            </header>
            {adding === 'certificate' ? (
              <UploadCertificate
                batchId={batch.id}
                onCancel={() => setAdding(null)}
                onDone={async () => {
                  setAdding(null);
                  await refresh();
                }}
              />
            ) : null}
            {batch.certificates.length === 0 ? (
              <p className="px-5 py-6 text-center text-xs text-warn-700">
                {t('quality.no_certificate')}
              </p>
            ) : (
              <ul className="divide-y divide-ink-100">
                {batch.certificates.map((item) => (
                  <li key={item.id} className="px-5 py-2.5">
                    <p className="text-xs font-medium text-ink-900">
                      {t(`quality.cert_${item.certificateType}`)}
                    </p>
                    <p className="code mt-0.5 truncate text-[0.6875rem] text-ink-500">
                      <bdi>{item.certificateNumber}</bdi>
                    </p>
                    <p dir="auto" className="mt-0.5 truncate text-[0.625rem] text-ink-400">
                      {item.issuingEntity}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* Release is a regulated signature, so the consequence is shown
            before it: a lot released in the quarantine bay stays unsellable
            until someone puts it away, and a pharmacist who signs expecting
            stock to appear and finds none stops trusting the screen. */}
        <section
          className={cn(
            'rounded-(--radius-card) p-5 shadow-(--shadow-card)',
            blockers.length === 0
              ? 'bg-accent-50 ring-1 ring-accent-200'
              : hasFailedInspection(batch)
                ? 'bg-danger-100 ring-1 ring-sev-critical/25'
                : 'bg-white',
          )}
        >
          <h3 className="text-xs font-semibold text-ink-900">{t('quality.outcome_title')}</h3>
          {/* The green line is only shown when release is actually
              available. On a lot that failed its cold-chain test it read as
              "166 units become sellable" above a disabled button, which is
              encouragement to do the one thing the screen exists to stop.
              The amber warning is shown either way: a lot in the wrong
              place is a second problem, and the sooner the warehouse hears
              about it the better. */}
          {outcome && outcome.unitsHeld > 0 ? (
            <p className="mt-2 flex items-start gap-2 text-xs">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn-500" aria-hidden />
              <span className="text-warn-700">
                <bdi className="font-semibold tabular-nums">{qty(outcome.unitsHeld)}</bdi>{' '}
                {t(
                  outcome.heldReason
                    ? `quality.held_${outcome.heldReason}`
                    : 'quality.outcome_held_pickface',
                )}
              </span>
            </p>
          ) : null}

          {/* Nothing booked in against the lot yet. Not an error — stock can
              be inspected on the dock before it is received — but releasing
              it would free nothing, and silence would read as "all clear". */}
          {batch.placements.length === 0 ? (
            <p className="mt-2 flex items-start gap-2 text-xs text-ink-500">
              <TriangleAlert className="mt-0.5 size-4 shrink-0 text-ink-400" aria-hidden />
              {t('quality.no_stock_booked')}
            </p>
          ) : null}
          {outcome && outcome.unitsSellable > 0 && blockers.length === 0 ? (
            <p className="mt-2 flex items-start gap-2 text-xs">
              <Check className="mt-0.5 size-4 shrink-0 text-accent-600" aria-hidden />
              <span className="text-accent-700">
                <bdi className="font-semibold tabular-nums">{qty(outcome.unitsSellable)}</bdi>{' '}
                {t('quality.outcome_sellable')}
              </span>
            </p>
          ) : null}

          {blockers.length > 0 ? (
            <ul className="mt-3 space-y-1">
              {blockers.map((blocker) => (
                <li key={blocker} className="flex items-start gap-2 text-[0.6875rem] text-ink-600">
                  <X className="mt-0.5 size-3 shrink-0 text-ink-400" aria-hidden />
                  {t(BLOCKER_KEY[blocker])}
                </li>
              ))}
            </ul>
          ) : null}

          {/* Named places, because "166 units held" sends nobody anywhere.
              A location code sends someone to the right aisle. */}
          {batch.placements.length > 0 ? (
            <ul className="mt-3 space-y-1 border-t border-ink-200/70 pt-3">
              {batch.placements.map((placement) => (
                <li
                  key={placement.locationId}
                  className="flex items-baseline gap-2 text-[0.6875rem]"
                >
                  <span className="code shrink-0 text-ink-500">
                    <bdi>{placement.locationCode}</bdi>
                  </span>
                  <span className="shrink-0 text-ink-700 tabular-nums">
                    <bdi>{qty(placement.quantity)}</bdi>
                  </span>
                  <span
                    className={cn(
                      'truncate',
                      placement.sellableAfterRelease ? 'text-accent-700' : 'text-warn-700',
                    )}
                  >
                    {t(
                      placement.sellableAfterRelease
                        ? 'quality.placement_sellable'
                        : 'quality.placement_held',
                    )}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}

          {/* The server refuses what it must refuse, whatever this screen
              offers. When it does, the reason goes here rather than into a
              toast that disappears before it is read. */}
          {failure ? (
            <p
              role="alert"
              dir="auto"
              className="mt-3 flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-[0.6875rem] text-danger-700"
            >
              <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
              {failure}
            </p>
          ) : null}

          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              size="md"
              variant={blockers.length === 0 ? 'success' : 'secondary'}
              disabled={blockers.length > 0 || busy}
              onClick={() => act.mutate('release')}
            >
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
              {t('quality.release')}
            </Button>
            <Button
              size="md"
              variant="secondary"
              disabled={busy || batch.status === 'released'}
              onClick={() => act.mutate('reject')}
            >
              {t('quality.reject')}
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
}
