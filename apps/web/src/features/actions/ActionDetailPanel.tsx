import { useTranslation } from 'react-i18next';
import { Clock, FileText, Paperclip, RotateCcw, ShieldAlert, X } from 'lucide-react';

import { cn } from '../../lib/cn';
import { dateTime, duration } from '../../lib/format';
import { Badge, Button } from '../../components/ui/primitives';
import {
  type Action,
  type RoleKey,
  SEVERITY_TONE,
  STATUS_TONE,
  type Verb,
  availableVerbs,
  cannotWork,
  dueVerdict,
  isOpen,
  withheldReason,
} from './action-data';

const PRIMARY_VERBS: Verb[] = ['acknowledge', 'start', 'submit', 'close'];

function SlaLine({ action, now }: { action: Action; now: number }) {
  const { t } = useTranslation();
  const verdict = dueVerdict(action, now);
  if (verdict.kind === 'none') return <span className="text-ink-500">{t('actions.no_due')}</span>;
  if (verdict.kind === 'done') return <span className="text-ink-500">{'\u2014'}</span>;
  const late = verdict.kind === 'late';
  return (
    <span className={cn('tabular-nums', late ? 'font-semibold text-danger-700' : 'text-ink-600')}>
      {/* Isolated: an Arabic sentence around a Western-digit duration
          otherwise reorders, and "3 h late" renders as "late h 3". */}
      <bdi>
        {late
          ? t('actions.late_by', { value: duration(verdict.ms) })
          : t('actions.due_in', { value: duration(verdict.ms) })}
      </bdi>
    </span>
  );
}

function Timeline({ action }: { action: Action }) {
  const { t } = useTranslation();
  return (
    <ol className="space-y-0">
      {action.transitions.map((step, index) => {
        const last = index === action.transitions.length - 1;
        const reopen = step.reason?.startsWith('reopened');
        const excuse = step.reason?.startsWith('excused');
        return (
          <li key={step.sequence} className="flex gap-3">
            <div className="flex flex-col items-center">
              <span
                className={cn(
                  'mt-1 size-2 shrink-0 rounded-full',
                  reopen ? 'bg-danger-500' : excuse ? 'bg-warn-500' : 'bg-brand-600',
                )}
              />
              {!last ? <span className="w-px flex-1 bg-ink-200" /> : null}
            </div>
            <div className={cn('min-w-0 pb-3', last && 'pb-0')}>
              <p className="text-[0.8125rem] text-ink-900">
                <span className="font-medium">{t(`action_status.${step.to_status}`)}</span>
                {step.actor_name ? (
                  <span className="text-ink-500">
                    {' · '}
                    <bdi>{step.actor_name}</bdi>
                  </span>
                ) : null}
              </p>
              {step.reason && step.reason !== 'raised' ? (
                <p dir="auto" className="mt-0.5 text-xs text-ink-500">
                  {step.reason}
                </p>
              ) : null}
              <p className="mt-0.5 text-[0.6875rem] text-ink-400 tabular-nums">
                <bdi dir="ltr">{dateTime(step.occurred_at)}</bdi>
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function ActionDetailPanel({
  action,
  viewerRole,
  now,
  onClose,
}: {
  action: Action;
  viewerRole: RoleKey;
  now: number;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const verbs = availableVerbs(action, viewerRole);
  const withheld = withheldReason(action, viewerRole);
  const blockedOnEvidence =
    action.requires_evidence && action.evidence.length === 0 && action.status === 'in_progress';
  const isOpenStatus = isOpen(action);

  return (
    <div className="fixed inset-0 z-50 flex">
      <button
        type="button"
        aria-label={t('common.close')}
        onClick={onClose}
        className="flex-1 bg-navy-950/40"
      />
      <aside className="flex w-full max-w-md flex-col bg-white shadow-(--shadow-raise)">
        <header className="flex items-start gap-3 border-b border-ink-100 px-4 py-3">
          <div className="min-w-0 flex-1">
            <p className="text-[0.6875rem] font-medium text-ink-500 tabular-nums">
              <bdi>{action.reference}</bdi>
            </p>
            <h2 dir="auto" className="mt-0.5 text-sm font-semibold text-ink-900">
              {action.title}
            </h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <Badge tone={SEVERITY_TONE[action.severity]}>
                {t(`severity.${action.severity}`)}
              </Badge>
              <Badge tone={STATUS_TONE[action.status]}>{t(`action_status.${action.status}`)}</Badge>
              <Badge tone="neutral">{t(`role.${action.assigned_role}`)}</Badge>
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label={t('common.close')}>
            <X className="size-4" aria-hidden />
          </Button>
        </header>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
          <div className="flex items-center gap-2 rounded-lg bg-ink-50 px-3 py-2 text-xs">
            <Clock className="size-3.5 shrink-0 text-ink-400" aria-hidden />
            <SlaLine action={action} now={now} />
            {action.excused_minutes > 0 ? (
              <span className="ms-auto text-warn-700">
                <bdi>
                  {t('actions.excused', { value: duration(action.excused_minutes * 60_000) })}
                </bdi>
              </span>
            ) : null}
          </div>

          {action.reopened_count > 0 ? (
            <p className="flex items-center gap-2 rounded-lg bg-danger-100 px-3 py-2 text-xs text-danger-700">
              <RotateCcw className="size-3.5 shrink-0" aria-hidden />
              {t('actions.reopened', { count: action.reopened_count })}
            </p>
          ) : null}

          {action.description ? (
            <p dir="auto" className="text-[0.8125rem] leading-relaxed text-ink-700">
              {action.description}
            </p>
          ) : null}

          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
            <dt className="text-ink-500">{t('actions.trigger')}</dt>
            <dd className="font-mono text-[0.6875rem] text-ink-700">
              <bdi>{action.trigger_code}</bdi>
            </dd>
            {action.source_label ? (
              <>
                <dt className="text-ink-500">{t('actions.source')}</dt>
                <dd className="text-ink-700">
                  <bdi>{action.source_label}</bdi>
                </dd>
              </>
            ) : null}
          </dl>

          <section>
            <h3 className="mb-2 text-xs font-semibold text-ink-900">{t('actions.evidence')}</h3>
            {action.evidence.length === 0 ? (
              <p
                className={cn(
                  'rounded-lg px-3 py-2 text-xs',
                  blockedOnEvidence ? 'bg-warn-100 text-warn-700' : 'bg-ink-50 text-ink-500',
                )}
              >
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
                      <p className="truncate text-xs font-medium text-ink-900">
                        <bdi>{item.label}</bdi>
                      </p>
                      {item.note ? (
                        <p className="text-[0.6875rem] text-ink-500">{item.note}</p>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="mb-2 text-xs font-semibold text-ink-900">{t('actions.timeline')}</h3>
            <Timeline action={action} />
          </section>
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
              {cannotWork(viewerRole) && isOpenStatus ? (
                <p className="flex items-start gap-2 text-[0.6875rem] text-ink-500">
                  <ShieldAlert className="mt-0.5 size-3 shrink-0 text-ink-400" aria-hidden />
                  {t('actions.guard_owner_review')}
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
                    disabled={verb === 'submit' && blockedOnEvidence}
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
