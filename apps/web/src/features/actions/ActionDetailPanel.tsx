import { Fragment, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileText, Loader2, Paperclip, RotateCcw, ShieldAlert, X } from 'lucide-react';

import { cn } from '../../lib/cn';
import { api } from '../../lib/api/client';
import { useDurationUnits } from '../../lib/useDurationUnits';
import { clockTime, dayKey, duration } from '../../lib/format';
import { Button } from '../../components/ui/primitives';
import {
  type Action,
  type RoleKey,
  SEVERITY_RAIL,
  type Verb,
  availableVerbs,
  cannotWork,
  dueVerdict,
  isOpen,
  withheldReason,
} from './action-data';
import { signInErrorMessage } from '../auth/errors';
import { type ApiActionDetail, toActionDetail } from './adapters';

const PRIMARY_VERBS: Verb[] = ['acknowledge', 'start', 'submit', 'close'];

const STATUS_DOT: Record<string, string> = {
  open: 'bg-ink-300',
  assigned: 'bg-brand-400',
  acknowledged: 'bg-brand-500',
  in_progress: 'bg-brand-600',
  pending_review: 'bg-warn-500',
  closed: 'bg-accent-600',
  rejected: 'bg-ink-300',
};

/**
 * The clock band, in the same language as the board: a filled red chip when
 * late, plain figures otherwise. The panel used a pale grey box, which made
 * a two-hour breach look calmer here than it did in the list it came from.
 */
function Clock({ action, now }: { action: Action; now: number }) {
  const { t } = useTranslation();
  const units = useDurationUnits();
  const verdict = dueVerdict(action, now);
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
      {verdict.kind === 'late' ? (
        <span className="inline-flex items-center rounded bg-sev-critical px-2 py-1 font-semibold text-white tabular-nums">
          <bdi>{t('actions.late_by', { value: duration(verdict.ms, units) })}</bdi>
        </span>
      ) : verdict.kind === 'due' ? (
        <span className="text-ink-700 tabular-nums">
          <bdi>{t('actions.due_in', { value: duration(verdict.ms, units) })}</bdi>
        </span>
      ) : (
        <span className="text-ink-400">{t('actions.no_due')}</span>
      )}

      {action.excused_minutes > 0 ? (
        <span className="text-warn-700 tabular-nums">
          <bdi>
            {t('actions.excused', { value: duration(action.excused_minutes * 60_000, units) })}
          </bdi>
        </span>
      ) : null}

      {action.reopened_count > 0 ? (
        <span className="inline-flex items-center gap-1 text-sev-critical">
          <RotateCcw className="size-3.5" aria-hidden />
          <bdi>{t('actions.reopened', { count: action.reopened_count })}</bdi>
        </span>
      ) : null}
    </div>
  );
}

/**
 * The history, grouped by day.
 *
 * Seven rows each stamped "2026-12-09" said the date six more times than it
 * needed to and buried the thing that actually varies, which is the hour.
 */
function Timeline({ action }: { action: Action }) {
  const { t } = useTranslation();
  const today = dayKey(new Date().toISOString());
  let lastDay = '';

  return (
    <div className="space-y-3">
      {action.transitions.map((step, index) => {
        const day = dayKey(step.occurred_at);
        const newDay = day !== lastDay;
        lastDay = day;
        const last = index === action.transitions.length - 1;
        const reopen = step.reason?.startsWith('reopened');
        const excuse = step.reason?.startsWith('excused');

        return (
          <Fragment key={step.sequence}>
            {newDay ? (
              <p className="code pt-1 text-[0.6875rem] text-ink-400">
                <bdi dir="ltr">{day === today ? t('actions.today') : day}</bdi>
              </p>
            ) : null}
            <div className="flex gap-3">
              <div className="flex w-2 flex-col items-center">
                <span
                  className={cn(
                    'mt-1.5 size-2 shrink-0 rounded-full',
                    reopen
                      ? 'bg-sev-critical'
                      : excuse
                        ? 'bg-warn-500'
                        : (STATUS_DOT[step.to_status] ?? 'bg-brand-600'),
                  )}
                />
                {!last ? <span className="mt-1 w-px flex-1 bg-ink-200" /> : null}
              </div>
              <div className="min-w-0 flex-1 pb-1">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-[0.8125rem] font-medium text-ink-900">
                    {t(`action_status.${step.to_status}`)}
                  </span>
                  <span className="code shrink-0 text-[0.6875rem] text-ink-400">
                    <bdi dir="ltr">{clockTime(step.occurred_at)}</bdi>
                  </span>
                </div>
                {step.actor_name ? (
                  <p className="text-xs text-ink-500">
                    <bdi>{step.actor_name}</bdi>
                  </p>
                ) : null}
                {step.reason && step.reason !== 'raised' ? (
                  // bdi, not dir="auto": a French reason would otherwise
                  // left-align and break out of the column its own status
                  // line sits in.
                  <p
                    className={cn('mt-0.5 text-xs', reopen ? 'text-sev-critical' : 'text-ink-500')}
                  >
                    <bdi>{step.reason}</bdi>
                  </p>
                ) : null}
              </div>
            </div>
          </Fragment>
        );
      })}
    </div>
  );
}

/** Which endpoint each verb calls, and what it needs sent with it. */
const VERB_PATH: Record<string, string> = {
  acknowledge: 'acknowledge',
  start: 'start',
  submit: 'submit',
  close: 'close',
  reject: 'reject',
  reopen: 'reopen',
};

export function ActionDetailPanel({
  actionId,
  viewerRole,
  now,
  onClose,
}: {
  actionId: string;
  viewerRole: RoleKey;
  now: number;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<string | null>(null);
  const [note, setNote] = useState('');

  const detailQuery = useQuery({
    queryKey: ['actions', 'detail', actionId],
    queryFn: () => api.getAt<ApiActionDetail>(`/api/v1/actions/${actionId}`),
  });

  const act = useMutation({
    mutationFn: (verb: string) => {
      // Closing and rejecting are decisions that go on the record, so the
      // server asks for a reason and will refuse without one.
      const body =
        verb === 'close'
          ? { note }
          : verb === 'reject' || verb === 'reopen'
            ? { reason: note }
            : undefined;
      return api.post(`/api/v1/actions/${actionId}/${VERB_PATH[verb] ?? verb}`, body);
    },
    onSuccess: async () => {
      setFailure(null);
      setNote('');
      await queryClient.invalidateQueries({ queryKey: ['actions'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  if (detailQuery.isPending || !detailQuery.data) {
    return (
      <div className="fixed inset-0 z-50 flex">
        <button
          type="button"
          aria-label={t('common.close')}
          onClick={onClose}
          className="flex-1 bg-navy-950/45"
        />
        <aside className="grid w-full max-w-md place-items-center bg-white shadow-(--shadow-raise)">
          <p className="flex items-center gap-2 text-sm text-ink-500">
            <Loader2 className="size-4 animate-spin" aria-hidden />
            {t('common.loading')}
          </p>
        </aside>
      </div>
    );
  }

  const action = toActionDetail(detailQuery.data);
  const busy = act.isPending;
  const verbs = availableVerbs(action, viewerRole);
  const withheld = withheldReason(action, viewerRole);
  const blockedOnEvidence =
    action.requires_evidence && action.evidence.length === 0 && action.status === 'in_progress';
  const openStatus = isOpen(action);

  return (
    <div className="fixed inset-0 z-50 flex">
      <button
        type="button"
        aria-label={t('common.close')}
        onClick={onClose}
        className="flex-1 bg-navy-950/45"
      />
      <aside className="relative flex w-full max-w-md flex-col bg-white shadow-(--shadow-raise)">
        {/* The same rail as the row it was opened from, so the panel reads as
            that row enlarged rather than as a different object. */}
        <span
          className={cn('absolute inset-y-0 start-0 w-[3px]', SEVERITY_RAIL[action.severity])}
          aria-hidden
        />

        <header className="border-b border-ink-100 ps-5 pe-3 pt-3 pb-4">
          <div className="flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="code text-[0.6875rem] text-ink-400">
                  <bdi>{action.reference}</bdi>
                </span>
                <span className={cn('size-1.5 rounded-full', SEVERITY_RAIL[action.severity])} />
                <span className="text-[0.6875rem] text-ink-500">
                  {t(`severity.${action.severity}`)}
                </span>
              </div>
              <h2
                dir="auto"
                className="mt-1 text-[0.9375rem] leading-snug font-semibold text-ink-900"
              >
                {action.title}
              </h2>
            </div>
            <Button variant="ghost" size="sm" onClick={onClose} aria-label={t('common.close')}>
              <X className="size-4" aria-hidden />
            </Button>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1.5">
              <span
                className={cn('size-1.5 rounded-full', STATUS_DOT[action.status])}
                aria-hidden
              />
              <span className="text-ink-700">{t(`action_status.${action.status}`)}</span>
            </span>
            <span className="text-ink-500">
              {t(`role.${action.assigned_role}`)}
              {action.assigned_user_name ? (
                <>
                  {' '}
                  <bdi className="text-ink-700">{action.assigned_user_name}</bdi>
                </>
              ) : null}
            </span>
          </div>

          <div className="mt-3">
            <Clock action={action} now={now} />
          </div>
        </header>

        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto ps-5 pe-4 py-4">
          {action.description ? (
            <p dir="auto" className="text-[0.8125rem] leading-relaxed text-ink-700">
              {action.description}
            </p>
          ) : null}

          <section>
            <h3 className="mb-2 text-xs font-semibold text-ink-900">{t('actions.evidence')}</h3>
            {action.evidence.length === 0 ? (
              <p
                className={cn(
                  'flex items-center gap-2 rounded-lg px-3 py-2 text-xs',
                  blockedOnEvidence ? 'bg-warn-100 text-warn-700' : 'bg-ink-50 text-ink-500',
                )}
              >
                {blockedOnEvidence ? <Paperclip className="size-3.5 shrink-0" aria-hidden /> : null}
                {blockedOnEvidence ? t('actions.evidence_required') : t('actions.no_evidence')}
              </p>
            ) : (
              <ul className="space-y-1.5">
                {action.evidence.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-start gap-2 rounded-lg bg-ink-50 px-3 py-2"
                  >
                    <FileText className="mt-0.5 size-3.5 shrink-0 text-ink-400" aria-hidden />
                    <div className="min-w-0">
                      <p className="code truncate text-xs text-ink-900">
                        <bdi>{item.label}</bdi>
                      </p>
                      {item.note ? (
                        <p dir="auto" className="mt-0.5 text-[0.6875rem] text-ink-500">
                          {item.note}
                        </p>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="mb-2.5 text-xs font-semibold text-ink-900">{t('actions.timeline')}</h3>
            <Timeline action={action} />
          </section>

          {/* The machine's own names for things, at the bottom where they
              belong: useful when someone reports a problem, noise otherwise. */}
          <dl className="space-y-1 border-t border-ink-100 pt-3 text-[0.6875rem]">
            <div className="flex gap-2">
              <dt className="shrink-0 text-ink-400">{t('actions.trigger')}</dt>
              <dd className="code min-w-0 truncate text-ink-600">
                <bdi>{action.trigger_code}</bdi>
              </dd>
            </div>
            {action.source_label ? (
              <div className="flex gap-2">
                <dt className="shrink-0 text-ink-400">{t('actions.source')}</dt>
                <dd className="code min-w-0 truncate text-ink-600">
                  <bdi>{action.source_label}</bdi>
                </dd>
              </div>
            ) : null}
          </dl>
        </div>

        <footer className="shrink-0 border-t border-ink-100 px-4 py-3">
          {withheld ? (
            <p className="flex items-start gap-2 text-xs text-ink-500">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0 text-ink-400" aria-hidden />
              {t(withheld)}
            </p>
          ) : (
            <div className="space-y-2">
              {/* The owner gets reject and excuse here but not submit. Saying
                  so beats leaving them to wonder where the button went. */}
              {cannotWork(viewerRole) && openStatus ? (
                <p className="flex items-start gap-2 text-[0.6875rem] text-ink-400">
                  <ShieldAlert className="mt-0.5 size-3 shrink-0" aria-hidden />
                  {t('actions.guard_owner_review')}
                </p>
              ) : null}
              {/* Closing or rejecting goes on the record, so the reason is
                  written here rather than invented by the server. */}
              {verbs.some((verb) => verb === 'close' || verb === 'reject') ? (
                <textarea
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  rows={2}
                  dir="auto"
                  placeholder={t('actions.closure_note_hint')}
                  className="w-full rounded-lg border border-ink-300 px-3 py-2 text-xs text-ink-900 placeholder:text-ink-400 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
                />
              ) : null}
              {failure ? (
                <p
                  role="alert"
                  dir="auto"
                  className="text-[0.6875rem] font-medium text-sev-critical"
                >
                  {failure}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                {verbs.map((verb) => (
                  <Button
                    key={verb}
                    size="sm"
                    variant={
                      PRIMARY_VERBS.includes(verb)
                        ? verb === 'close'
                          ? 'success'
                          : 'primary'
                        : 'secondary'
                    }
                    // Disabled rather than hidden: the worker should see that
                    // submitting is the next step and that evidence is what is
                    // standing in the way.
                    disabled={busy || (verb === 'submit' && blockedOnEvidence)}
                    onClick={() => (verb === 'evidence' ? undefined : act.mutate(verb))}
                    className="whitespace-nowrap"
                  >
                    {verb === 'evidence' ? <Paperclip className="size-3.5" aria-hidden /> : null}
                    {t(`actions.verb_${verb}`)}
                  </Button>
                ))}
              </div>
            </div>
          )}
        </footer>
      </aside>
    </div>
  );
}
