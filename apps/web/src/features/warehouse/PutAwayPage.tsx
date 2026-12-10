import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Loader2,
  Lock,
  LockOpen,
  Printer,
  Snowflake,
  Thermometer,
  TriangleAlert,
  X,
} from 'lucide-react';

import { cn } from '../../lib/cn';
import { qty } from '../../lib/format';
import { api } from '../../lib/api/client';
import { Button } from '../../components/ui/primitives';
import { ScannerInput } from '../../components/ui/ScannerInput';
import { signInErrorMessage } from '../auth/errors';
import { type ApiPutAwayQueue, toQueue } from './adapters';
import {
  type GateFailure,
  type Location,
  type ScannedBatch,
  type TemperatureClass,
  evaluate,
  needsSecure,
  rankLocations,
  requiredTemperature,
  temperatureKey,
} from './putaway-data';

function TempIcon({ value, className }: { value: TemperatureClass; className?: string }) {
  const Icon = value === 'ambient' ? Thermometer : Snowflake;
  return <Icon className={cn('size-3.5 shrink-0', className)} aria-hidden />;
}

/** What the lot needs, next to what the chosen location gives it. */
function Conditions({ batch, location }: { batch: ScannedBatch; location: Location | null }) {
  const { t } = useTranslation();
  const needTemp = requiredTemperature(batch.storageClass);
  const needLock = needsSecure(batch.storageClass);
  const tempOk = location ? location.temperature === needTemp : null;
  const lockOk = location ? !needLock || location.secure : null;

  const Row = ({
    ok,
    need,
    give,
    icon,
  }: {
    ok: boolean | null;
    need: string;
    give: string | null;
    icon: React.ReactNode;
  }) => (
    <div className="flex items-center gap-3 py-1.5">
      <span className="flex w-5 shrink-0 justify-center">
        {ok === null ? (
          <span className="size-1.5 rounded-full bg-ink-300" />
        ) : ok ? (
          <Check className="size-4 text-accent-600" aria-hidden />
        ) : (
          <X className="size-4 text-sev-critical" aria-hidden />
        )}
      </span>
      <span className="flex min-w-0 flex-1 items-center gap-1.5 text-xs text-ink-700">
        {icon}
        <span className="truncate">{need}</span>
      </span>
      {give ? (
        <span
          className={cn(
            'shrink-0 text-xs',
            ok === false ? 'font-medium text-sev-critical' : 'text-ink-500',
          )}
        >
          {give}
        </span>
      ) : null}
    </div>
  );

  return (
    <div className="divide-y divide-ink-100">
      <Row
        ok={tempOk}
        need={t(temperatureKey(needTemp))}
        give={location ? t(temperatureKey(location.temperature)) : null}
        icon={<TempIcon value={needTemp} className="text-ink-400" />}
      />
      {needLock ? (
        <Row
          ok={lockOk}
          need={t('warehouse.secure_yes')}
          give={
            location ? t(location.secure ? 'warehouse.secure_yes' : 'warehouse.secure_no') : null
          }
          icon={<Lock className="size-3.5 shrink-0 text-ink-400" aria-hidden />}
        />
      ) : null}
    </div>
  );
}

function LocationRow({
  location,
  batch,
  selected,
  onSelect,
}: {
  location: Location;
  batch: ScannedBatch;
  selected: boolean;
  onSelect: () => void;
}) {
  const { t } = useTranslation();
  const verdict = evaluate(batch, location);
  return (
    <li className="relative">
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={cn(
          'flex w-full items-center gap-3 py-2.5 ps-4 pe-3 text-start transition-colors',
          selected ? 'bg-brand-50' : 'hover:bg-ink-50',
        )}
      >
        <span
          className={cn(
            'absolute inset-y-0 start-0 w-[3px]',
            verdict.suitable ? 'bg-accent-500' : 'bg-ink-200',
          )}
          aria-hidden
        />
        <span className="code w-16 shrink-0 text-xs font-medium text-ink-900">
          <bdi>{location.code}</bdi>
        </span>
        <span className="min-w-0 flex-1">
          <span dir="auto" className="block truncate text-xs text-ink-700">
            {location.name}
          </span>
          <span className="mt-0.5 flex items-center gap-2 text-[0.6875rem] text-ink-400">
            <span className="inline-flex items-center gap-1">
              <TempIcon value={location.temperature} />
              {t(temperatureKey(location.temperature))}
            </span>
            {location.secure ? (
              <Lock className="size-3" aria-hidden />
            ) : (
              <LockOpen className="size-3 opacity-40" aria-hidden />
            )}
          </span>
        </span>
        <span className="w-5 shrink-0 text-center">
          {verdict.suitable ? (
            <Check className="inline size-4 text-accent-600" aria-hidden />
          ) : (
            <TriangleAlert className="inline size-3.5 text-ink-300" aria-hidden />
          )}
        </span>
      </button>
    </li>
  );
}

// A failure names what is actually wrong. Reusing a nearby label — "storage
// conditions" for a temperature mismatch — leaves the storeman to guess
// which of the two conditions he broke.
const FAILURE_KEY: Record<GateFailure, string> = {
  not_released: 'warehouse.fail_not_released',
  not_pickable_location: 'warehouse.fail_not_pickable_location',
  wrong_temperature: 'warehouse.fail_wrong_temperature',
  not_secure: 'warehouse.fail_not_secure',
};

export function PutAwayPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [locationId, setLocationId] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const queueQuery = useQuery({
    queryKey: ['inventory', 'put-aways'],
    queryFn: () => api.get('/api/v1/inventory/put-aways'),
  });

  const { batches, locations } = useMemo(
    () =>
      queueQuery.data
        ? toQueue(queueQuery.data as ApiPutAwayQueue)
        : { batches: [], locations: [] },
    [queueQuery.data],
  );

  // The selection follows the queue: a lot that has just been put away is
  // gone from it, and the next carton should already be in hand.
  const batch = batches.find((item) => item.batchId === selectedBatchId) ?? batches[0] ?? null;

  const ranked = useMemo(() => (batch ? rankLocations(batch, locations) : []), [batch, locations]);
  const location = useMemo(
    () => ranked.find((item) => item.id === locationId) ?? null,
    [ranked, locationId],
  );
  const verdict = batch && location ? evaluate(batch, location) : null;

  const move = useMutation({
    mutationFn: () =>
      api.post('/api/v1/inventory/put-aways', {
        batch_id: batch!.batchId,
        from_location_id: batch!.fromLocation.id,
        to_location_id: location!.id,
        quantity: batch!.quantity,
      }),
    onSuccess: async () => {
      setFailure(null);
      setSelectedBatchId(null);
      setLocationId(null);
      // Put-away changes what is sellable, so the quality and action views
      // are stale too.
      await queryClient.invalidateQueries({ queryKey: ['inventory'] });
      await queryClient.invalidateQueries({ queryKey: ['quality'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  if (queueQuery.isPending) {
    return (
      <p className="flex items-center justify-center gap-2 py-16 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  if (queueQuery.error) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('common.error_title')}</p>
        <p dir="auto" className="mt-1 text-xs text-ink-500">
          {signInErrorMessage(queueQuery.error, t)}
        </p>
      </div>
    );
  }

  if (!batch) {
    return (
      <div className="rounded-(--radius-card) bg-white px-5 py-16 text-center shadow-(--shadow-card)">
        <p className="text-sm font-medium text-ink-900">{t('warehouse.queue_clear')}</p>
        <p className="mt-1 text-xs text-ink-500">{t('warehouse.queue_clear_hint')}</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
        <div className="px-5 pt-4 pb-3">
          <ScannerInput
            placeholder={t('warehouse.scan_hint')}
            onScan={(result) => {
              // A GS1 DataMatrix carries the lot in AI 10; a plain linear
              // barcode gives only its raw digits, so both are tried.
              const needle = (result.batch ?? result.raw).toLowerCase();
              const found = batches.find((item) => item.batchNumber.toLowerCase().includes(needle));
              if (found) {
                setSelectedBatchId(found.batchId);
                setLocationId(null);
              }
            }}
          />
        </div>

        {/* Labels for everything on the dock, printed before the cartons
            go up: the barcode on them is what this screen's scanner reads
            back, so an unlabelled carton is a carton nobody can scan. */}
        <div className="border-t border-ink-100 px-5 py-2">
          <Link
            to={`/print/labels?${batches.map((item) => `batch=${item.batchId}`).join('&')}`}
            target="_blank"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand-700 hover:underline"
          >
            <Printer className="size-3.5" aria-hidden />
            {t('print.print_labels')}
          </Link>
        </div>

        {/* The three cartons on the dock, as a strip: this screen is used
            standing up with a scanner, so switching between them has to be
            one tap and not a dropdown. */}
        <div className="flex gap-2 border-t border-ink-100 px-5 py-3">
          {batches.map((item) => (
            <button
              key={item.batchId}
              type="button"
              onClick={() => {
                setSelectedBatchId(item.batchId);
                setLocationId(null);
              }}
              aria-pressed={item.batchId === batch.batchId}
              className={cn(
                'min-w-0 flex-1 rounded-lg px-3 py-2 text-start transition-colors',
                item.batchId === batch.batchId
                  ? 'bg-navy-950 text-white'
                  : 'bg-ink-50 text-ink-700 hover:bg-ink-100',
              )}
            >
              <span className="code block truncate text-[0.6875rem] opacity-70">
                <bdi>{item.batchNumber}</bdi>
              </span>
              <span dir="auto" className="block truncate text-xs font-medium">
                {item.productName}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
          <header className="flex items-center justify-between gap-3 border-b border-ink-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-ink-900">{t('warehouse.suggested')}</h2>
          </header>
          <ul className="divide-y divide-ink-100">
            {ranked.map((item) => (
              <LocationRow
                key={item.id}
                location={item}
                batch={batch}
                selected={item.id === locationId}
                onSelect={() => setLocationId(item.id)}
              />
            ))}
          </ul>
        </section>

        <aside className="space-y-4">
          <div className="rounded-(--radius-card) bg-white p-5 shadow-(--shadow-card)">
            <p className="code text-[0.6875rem] text-ink-400">
              <bdi>{batch.batchNumber}</bdi>
            </p>
            <h2 dir="auto" className="mt-0.5 text-sm font-semibold text-ink-900">
              {batch.productName}
            </h2>
            <div className="mt-3 flex items-center gap-2 text-xs text-ink-600">
              <span className="code">
                <bdi>{batch.fromLocation.code}</bdi>
              </span>
              <ArrowRight className="flip-rtl size-3.5 text-ink-300" aria-hidden />
              <span className={cn('code', location ? 'font-medium text-ink-900' : 'text-ink-300')}>
                <bdi>{location?.code ?? '—'}</bdi>
              </span>
              <span className="ms-auto tabular-nums">
                <bdi>{qty(batch.quantity)}</bdi>
              </span>
            </div>

            <h3 className="mt-4 mb-1 text-xs font-semibold text-ink-900">
              {t('warehouse.conditions')}
            </h3>
            <Conditions batch={batch} location={location} />
          </div>

          {/* The verdict, stated before the carton is carried anywhere. */}
          <div
            className={cn(
              'rounded-(--radius-card) p-4 shadow-(--shadow-card)',
              verdict === null
                ? 'bg-white'
                : verdict.sellableAfter
                  ? 'bg-accent-50 ring-1 ring-accent-200'
                  : 'bg-danger-100 ring-1 ring-sev-critical/25',
            )}
          >
            {verdict === null ? (
              <p className="text-xs text-ink-500">{t('warehouse.pick_location')}</p>
            ) : (
              <>
                <p
                  className={cn(
                    'flex items-start gap-2 text-xs font-medium',
                    verdict.sellableAfter ? 'text-accent-700' : 'text-sev-critical',
                  )}
                >
                  {verdict.sellableAfter ? (
                    <Check className="mt-0.5 size-4 shrink-0" aria-hidden />
                  ) : (
                    <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                  )}
                  {t(verdict.sellableAfter ? 'warehouse.gate_pass' : 'warehouse.gate_fail')}
                </p>
                {verdict.failures.length > 0 ? (
                  <ul className="mt-2 space-y-0.5 ps-6">
                    {verdict.failures.map((failure) => (
                      <li key={failure} className="text-[0.6875rem] text-ink-600">
                        {t(FAILURE_KEY[failure])}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {failure ? (
                  <p
                    role="alert"
                    dir="auto"
                    className="mt-2 text-[0.6875rem] font-medium text-sev-critical"
                  >
                    {failure}
                  </p>
                ) : null}
                <Button
                  size="sm"
                  variant={verdict.sellableAfter ? 'success' : 'secondary'}
                  className="mt-3 w-full justify-center"
                  disabled={!verdict.suitable || move.isPending}
                  onClick={() => move.mutate()}
                >
                  {move.isPending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
                  {t('warehouse.confirm')}
                </Button>
              </>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
