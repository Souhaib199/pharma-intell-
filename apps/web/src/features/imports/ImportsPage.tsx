import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileSpreadsheet, Upload } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { dateTime, isoDate, money, qty } from '../../lib/format';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  LoadingBlock,
  type Tone,
} from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import { useSession } from '../auth/AuthProvider';
import { can } from '../auth/session';
import {
  type ApiImport,
  type ApiOpeningBalance,
  BUCKETS,
  type ImportKind,
  type ImportReport,
  type ImportStatus,
  KINDS,
  READ_PERMISSION,
  WRITE_PERMISSION,
  templateCsv,
  toBalance,
  toReport,
  totalsByBucket,
} from './import-data';

const STATUS_TONE: Record<ImportStatus, Tone> = {
  validated: 'brand',
  invalid: 'danger',
  committed: 'success',
  discarded: 'neutral',
};

function downloadTemplate(kind: ImportKind, required: string[], optional: string[]) {
  const blob = new Blob([templateCsv(required, optional)], { type: 'text/csv;charset=utf-8' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = `${kind}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** The columns a file of this kind takes, and a blank file to fill in. */
function TemplateCard({ kind }: { kind: ImportKind }) {
  const { t } = useTranslation();
  const template = useQuery({
    queryKey: ['imports', 'template', kind],
    staleTime: Infinity,
    queryFn: () =>
      api.getAt<{ required_columns: string[]; optional_columns: string[] }>(
        `/api/v1/imports/templates/${kind}`,
      ),
  });
  if (!template.data) return null;
  const { required_columns: required, optional_columns: optional } = template.data;
  return (
    <div className="space-y-2 px-4 py-3 text-xs">
      <p className="text-ink-600">{t(`imports.about_${kind}`)}</p>
      <p className="flex flex-wrap items-center gap-1.5">
        <span className="text-ink-500">{t('imports.required')}</span>
        {required.map((column) => (
          <code key={column} className="rounded bg-ink-100 px-1.5 py-0.5 text-ink-800" dir="ltr">
            {column}
          </code>
        ))}
      </p>
      {optional.length > 0 ? (
        <p className="flex flex-wrap items-center gap-1.5">
          <span className="text-ink-500">{t('imports.optional')}</span>
          {optional.map((column) => (
            <code key={column} className="rounded bg-ink-50 px-1.5 py-0.5 text-ink-600" dir="ltr">
              {column}
            </code>
          ))}
        </p>
      ) : null}
      <Button
        size="sm"
        variant="secondary"
        onClick={() => downloadTemplate(kind, required, optional)}
      >
        <Download className="size-3.5" aria-hidden />
        {t('imports.blank_file')}
      </Button>
    </div>
  );
}

/** What the server found in the file, and the way forward from there. */
function ReportCard({ report, writable }: { report: ImportReport; writable: boolean }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<string | null>(null);
  const act = useMutation({
    mutationFn: (step: 'commit' | 'discard') =>
      api.post<ApiImport>(`/api/v1/imports/${report.id}/${step}`),
    onSuccess: async (result) => {
      setFailure(null);
      queryClient.setQueryData(['imports', 'report', report.id], toReport(result));
      await queryClient.invalidateQueries({ queryKey: ['imports', 'list'] });
      await queryClient.invalidateQueries({ queryKey: ['opening-balances'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            <FileSpreadsheet className="size-4 text-ink-400" aria-hidden />
            <span dir="auto">{report.filename}</span>
            <Badge tone={STATUS_TONE[report.status]}>{t(`imports.status_${report.status}`)}</Badge>
          </span>
        }
        hint={t('imports.counts', { rows: report.rowCount, errors: report.errorCount })}
      />

      {report.fileErrors.length > 0 ? (
        <ul className="space-y-1 bg-danger-100 px-4 py-3 text-xs text-danger-700">
          {report.fileErrors.map((message) => (
            <li key={message} dir="auto">
              {message}
            </li>
          ))}
        </ul>
      ) : null}

      {report.errors.length > 0 ? (
        <div className="max-h-96 overflow-auto">
          <table className="w-full min-w-[32rem]">
            <thead className="sticky top-0 bg-white">
              <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                <th className="px-4 py-2 text-start font-medium">{t('imports.line')}</th>
                <th className="px-3 py-2 text-start font-medium">{t('imports.column')}</th>
                <th className="px-4 py-2 text-start font-medium">{t('imports.problem')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 text-xs">
              {report.errors.map((error, index) => (
                <tr key={`${error.row}-${error.field}-${index}`}>
                  <td className="px-4 py-2 text-ink-700 tabular-nums">
                    <bdi>{error.row}</bdi>
                  </td>
                  <td className="px-3 py-2 text-ink-600" dir="ltr">
                    {error.field ?? '—'}
                  </td>
                  <td className="px-4 py-2 text-ink-900" dir="auto">
                    {error.message}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3 border-t border-ink-100 px-4 py-3 text-xs">
        {report.status === 'validated' ? (
          <>
            <p className="text-ink-600">{t('imports.ready_note', { count: report.rowCount })}</p>
            {writable ? (
              <>
                <Button size="sm" loading={act.isPending} onClick={() => act.mutate('commit')}>
                  {t('imports.apply', { count: report.rowCount })}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => act.mutate('discard')}>
                  {t('imports.set_aside')}
                </Button>
              </>
            ) : null}
          </>
        ) : null}
        {report.status === 'invalid' ? (
          <p className="text-ink-600">{t('imports.fix_note')}</p>
        ) : null}
        {report.status === 'committed' ? (
          <p className="text-accent-700">{t('imports.applied_note', { count: report.rowCount })}</p>
        ) : null}
        {failure ? (
          <p role="alert" dir="auto" className="text-danger-700">
            {failure}
          </p>
        ) : null}
      </div>
    </Card>
  );
}

function OpeningBalances() {
  const { t } = useTranslation();
  const balances = useQuery({
    queryKey: ['opening-balances'],
    queryFn: async () =>
      ((await api.getAt<ApiOpeningBalance[]>('/api/v1/receivables/opening-balances')) ?? []).map(
        toBalance,
      ),
  });
  const items = balances.data ?? [];
  const totals = totalsByBucket(items);
  const currency = items[0]?.currency ?? 'DZD';

  return (
    <Card className="overflow-hidden">
      <CardHeader title={t('imports.balances_title')} hint={t('imports.balances_hint')} />
      {balances.isPending ? (
        <LoadingBlock label={t('common.loading')} />
      ) : items.length === 0 ? (
        <EmptyState title={t('imports.no_balances')} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 border-b border-ink-100 px-4 py-3 sm:grid-cols-5">
            {BUCKETS.map((bucket) => (
              <div key={bucket}>
                <p className="text-[0.6875rem] text-ink-500">{t(`imports.bucket_${bucket}`)}</p>
                <p
                  className={cn(
                    'mt-0.5 text-sm font-semibold tabular-nums',
                    bucket === '90_plus' && totals[bucket] > 0
                      ? 'text-sev-critical'
                      : 'text-ink-900',
                  )}
                >
                  <bdi>{money(totals[bucket], currency)}</bdi>
                </p>
              </div>
            ))}
          </div>
          <div className="max-h-96 overflow-auto">
            <table className="w-full min-w-[40rem]">
              <thead className="sticky top-0 bg-white">
                <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                  <th className="px-4 py-2 text-start font-medium">{t('imports.pharmacy')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('imports.document')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('imports.due')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('imports.overdue_days')}</th>
                  <th className="px-4 py-2 text-end font-medium">{t('imports.amount')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 text-xs">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-2">
                      <span className="font-medium text-ink-900" dir="auto">
                        {item.pharmacyName}
                      </span>
                      <span className="ms-1.5 text-ink-500" dir="ltr">
                        {item.pharmacyCode}
                      </span>
                    </td>
                    <td className="px-3 py-2" dir="ltr">
                      {item.documentNumber}
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      <bdi>{isoDate(item.dueDate)}</bdi>
                    </td>
                    <td className="px-3 py-2 text-end tabular-nums">
                      {item.daysOverdue > 0 ? (
                        <bdi className="text-danger-700">{qty(item.daysOverdue)}</bdi>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-4 py-2 text-end font-medium tabular-nums">
                      <bdi>{money(item.amount, item.currency)}</bdi>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="border-t border-ink-100 px-4 py-2.5 text-[0.6875rem] text-ink-500">
        {t('imports.balances_note')}
      </p>
    </Card>
  );
}

export function ImportsPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const session = useSession();
  const readable = KINDS.filter((kind) => can(session, READ_PERMISSION[kind]));
  const [kind, setKind] = useState<ImportKind>(readable[0] ?? 'catalogue');
  const [current, setCurrent] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const writable = can(session, WRITE_PERMISSION[kind]);

  const history = useQuery({
    queryKey: ['imports', 'list'],
    queryFn: async () => ((await api.getAt<ApiImport[]>('/api/v1/imports')) ?? []).map(toReport),
  });
  const report = useQuery({
    queryKey: ['imports', 'report', current],
    enabled: current !== null,
    queryFn: async () => toReport(await api.getAt<ApiImport>(`/api/v1/imports/${current}`)),
  });

  const stage = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append('file', file);
      return api.upload<ApiImport>(`/api/v1/imports/${kind}`, form);
    },
    onSuccess: async (result) => {
      setFailure(null);
      const parsed = toReport(result);
      queryClient.setQueryData(['imports', 'report', parsed.id], parsed);
      setCurrent(parsed.id);
      await queryClient.invalidateQueries({ queryKey: ['imports', 'list'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  const past = (history.data ?? []).filter((item) => item.kind === kind);

  return (
    <div className="space-y-4">
      <div className="flex gap-0.5 rounded-lg bg-ink-100 p-0.5 sm:w-fit">
        {readable.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={option === kind}
            onClick={() => {
              setKind(option);
              setCurrent(null);
              setFailure(null);
            }}
            className={cn(
              'h-8 flex-1 rounded-md px-3 text-xs font-medium transition-colors',
              option === kind ? 'bg-navy-950 text-white' : 'text-ink-600 hover:bg-white/60',
            )}
          >
            {t(`imports.kind_${option}`)}
          </button>
        ))}
      </div>

      <Card>
        <CardHeader
          title={t(`imports.kind_${kind}`)}
          hint={t('imports.dry_run_hint')}
          action={
            writable ? (
              <>
                <input
                  ref={input}
                  type="file"
                  accept=".csv,.txt,text/csv"
                  className="hidden"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) stage.mutate(file);
                    event.target.value = '';
                  }}
                />
                <Button size="sm" loading={stage.isPending} onClick={() => input.current?.click()}>
                  <Upload className="size-3.5" aria-hidden />
                  {t('imports.check_file')}
                </Button>
              </>
            ) : null
          }
        />
        <TemplateCard kind={kind} />
        {failure ? (
          <p role="alert" dir="auto" className="px-4 pb-3 text-xs text-danger-700">
            {failure}
          </p>
        ) : null}
      </Card>

      {report.data ? <ReportCard report={report.data} writable={writable} /> : null}

      {past.length > 0 ? (
        <Card className="overflow-hidden">
          <CardHeader title={t('imports.history_title')} />
          <ul className="divide-y divide-ink-100 text-xs">
            {past.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => setCurrent(item.id)}
                  className={cn(
                    'flex w-full flex-wrap items-center gap-2 px-4 py-2.5 text-start hover:bg-ink-50',
                    item.id === current && 'bg-brand-50',
                  )}
                >
                  <span className="font-medium text-ink-900" dir="auto">
                    {item.filename}
                  </span>
                  <Badge tone={STATUS_TONE[item.status]}>
                    {t(`imports.status_${item.status}`)}
                  </Badge>
                  <span className="text-ink-500">
                    {t('imports.counts', { rows: item.rowCount, errors: item.errorCount })}
                  </span>
                  <span className="ms-auto text-ink-400">
                    <bdi>{dateTime(item.createdAt)}</bdi>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {kind === 'opening_receivables' ? <OpeningBalances /> : null}
    </div>
  );
}
