import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { ChevronRight, Loader2, Paperclip, Plus, RotateCcw } from 'lucide-react';

import { cn } from '../../lib/cn';
import { api } from '../../lib/api/client';
import { useDurationUnits } from '../../lib/useDurationUnits';
import { duration, qty } from '../../lib/format';
import { Button } from '../../components/ui/primitives';
import { ActionDetailPanel } from './ActionDetailPanel';
import { signInErrorMessage } from '../auth/errors';
import { type ApiAction, type ApiActionPage, type ApiActionSummary, toAction } from './adapters';
import {
  type Action,
  type ActionFilters,
  EMPTY_FILTERS,
  type RoleKey,
  SEVERITY_ORDER,
  SEVERITY_RAIL,
  type Severity,
  dueVerdict,
  elapsedFraction,
  rolesVisibleTo,
  isOverdue,
} from './action-data';

const ROLES: RoleKey[] = ['quality_pharmacist', 'comptable', 'order_desk', 'warehouse'];

const STATUS_DOT: Record<string, string> = {
  open: 'bg-ink-300',
  assigned: 'bg-brand-400',
  acknowledged: 'bg-brand-500',
  in_progress: 'bg-brand-600',
  pending_review: 'bg-warn-500',
  closed: 'bg-accent-600',
  rejected: 'bg-ink-300',
};

/* -------------------------------------------------------------- masthead */

/** The one loud figure on the screen, carried in the dark header. */
export function OverdueMasthead({ count }: { count: number }) {
  const { t } = useTranslation();
  if (count === 0) {
    return (
      <span className="hidden text-xs text-accent-400 sm:block">{t('actions.none_overdue')}</span>
    );
  }
  return (
    <div className="hidden items-baseline gap-2 rounded-lg bg-sev-critical/20 px-3 py-1.5 ring-1 ring-sev-critical/45 sm:flex">
      <span className="text-[1.75rem] leading-none font-semibold text-white tabular-nums">
        <bdi>{qty(count)}</bdi>
      </span>
      <span className="text-xs text-white/70">{t('actions.tile_overdue')}</span>
    </div>
  );
}

/* ----------------------------------------------------------------- strip */

/**
 * One bonded panel split by hairlines, not four floating cards.
 *
 * Four identical white boxes gave every figure the same weight, so two
 * overdue actions read no louder than one closed last week.
 */
function Strip({
  summary,
}: {
  summary: {
    overdue: number;
    open: number;
    critical: number;
    closedThisWeek: number;
    awaitingReview: number;
  };
}) {
  const { t } = useTranslation();
  // No overdue cell: the masthead and the rail badge already carry it, and
  // saying it a third time 200px away just spends the reader's attention.
  const cells = [
    { key: 'tile_open', value: summary.open, tone: 'text-ink-900' },
    { key: 'tile_critical', value: summary.critical, tone: 'text-sev-critical' },
    { key: 'tile_review', value: summary.awaitingReview, tone: 'text-warn-700' },
    { key: 'tile_closed_week', value: summary.closedThisWeek, tone: 'text-accent-700' },
  ];
  return (
    <div className="grid grid-cols-2 divide-ink-200 overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card) sm:grid-cols-4 sm:divide-x rtl:sm:divide-x-reverse">
      {cells.map((cell) => (
        <div key={cell.key} className="px-4 py-3">
          <p className="truncate text-xs text-ink-500">{t(`actions.${cell.key}`)}</p>
          <p className={cn('mt-1 text-2xl leading-none font-semibold tabular-nums', cell.tone)}>
            {qty(cell.value)}
          </p>
        </div>
      ))}
    </div>
  );
}

/* --------------------------------------------------------------- filters */

function Chip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        'h-7 rounded-md px-2.5 text-xs font-medium whitespace-nowrap transition-colors',
        active ? 'bg-navy-950 text-white' : 'text-ink-600 hover:bg-ink-100',
      )}
    >
      {children}
    </button>
  );
}

function FilterBar({
  filters,
  onChange,
  counts,
  roles,
}: {
  filters: ActionFilters;
  onChange: (next: ActionFilters) => void;
  counts: Record<Severity, number>;
  roles: RoleKey[];
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-center gap-x-1 gap-y-2">
      <div className="flex items-center gap-0.5 rounded-lg bg-ink-100 p-0.5">
        <Chip
          active={filters.openOnly && !filters.overdueOnly && !filters.mineOnly}
          onClick={() =>
            onChange({ ...filters, openOnly: true, overdueOnly: false, mineOnly: false })
          }
        >
          {t('actions.filter_open_only')}
        </Chip>
        <Chip
          active={filters.overdueOnly}
          onClick={() => onChange({ ...filters, overdueOnly: !filters.overdueOnly })}
        >
          {t('actions.filter_overdue_only')}
        </Chip>
        <Chip
          active={filters.mineOnly}
          onClick={() => onChange({ ...filters, mineOnly: !filters.mineOnly })}
        >
          {t('actions.filter_mine')}
        </Chip>
      </div>

      <span className="mx-1.5 h-5 w-px bg-ink-200" aria-hidden />

      {roles.map((role) => (
        <Chip
          key={role}
          active={filters.role === role}
          onClick={() => onChange({ ...filters, role: filters.role === role ? null : role })}
        >
          {t(`role.${role}`)}
        </Chip>
      ))}

      <span className="mx-1.5 h-5 w-px bg-ink-200" aria-hidden />

      {/* Doubles as the legend for the rails: this swatch is the same colour
          as the bar at the start of a matching row. */}
      {SEVERITY_ORDER.map((severity: Severity) => (
        <button
          key={severity}
          type="button"
          aria-pressed={filters.severity === severity}
          onClick={() =>
            onChange({ ...filters, severity: filters.severity === severity ? null : severity })
          }
          className={cn(
            'flex h-7 items-center gap-1.5 rounded-md px-2 text-xs font-medium whitespace-nowrap transition-colors',
            filters.severity === severity
              ? 'bg-navy-950 text-white'
              : 'text-ink-600 hover:bg-ink-100',
          )}
        >
          <span className={cn('size-2 rounded-xs', SEVERITY_RAIL[severity])} aria-hidden />
          {t(`severity.${severity}`)}
          <span className="tabular-nums opacity-55">
            <bdi>{counts[severity]}</bdi>
          </span>
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ board */

/**
 * The rail: severity by colour, time spent by fill.
 *
 * It replaces a severity dot, a severity pill and a column of progress bars
 * with one mark that is readable from across a room.
 */
function Rail({ action, now }: { action: Action; now: number }) {
  const spent = elapsedFraction(action, now);
  const late = isOverdue(action, now);
  const done = Boolean(action.closed_at);
  return (
    <span className="absolute inset-y-0 start-0 w-[3px] overflow-hidden bg-ink-200" aria-hidden>
      <span
        className={cn(
          'absolute inset-x-0 top-0 block',
          done ? 'bg-accent-500' : SEVERITY_RAIL[action.severity],
        )}
        style={{ height: done || late ? '100%' : `${Math.min(spent, 1) * 100}%` }}
      />
    </span>
  );
}

function Due({ action, now }: { action: Action; now: number }) {
  const { t } = useTranslation();
  const units = useDurationUnits();
  const verdict = dueVerdict(action, now);
  if (verdict.kind === 'none' || verdict.kind === 'done') {
    return <span className="text-xs text-ink-300">—</span>;
  }
  if (verdict.kind === 'late') {
    return (
      <span className="inline-flex items-center rounded bg-sev-critical px-1.5 py-0.5 text-xs font-semibold text-white tabular-nums">
        <bdi>{t('actions.late_by', { value: duration(verdict.ms, units) })}</bdi>
      </span>
    );
  }
  return (
    <span className="text-xs text-ink-500 tabular-nums">
      <bdi>{t('actions.due_in', { value: duration(verdict.ms, units) })}</bdi>
    </span>
  );
}

function initials(name: string | null): string {
  if (!name) return '—';
  const parts = name.replace(/^Dr\.?\s+/i, '').split(/\s+/);
  return (parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '');
}

function Board({
  actions,
  now,
  onOpen,
}: {
  actions: Action[];
  now: number;
  onOpen: (action: Action) => void;
}) {
  const { t } = useTranslation();
  return (
    <ul className="divide-y divide-ink-100">
      {actions.map((action) => {
        const late = isOverdue(action, now);
        const needsEvidence = action.requires_evidence && action.evidence.length === 0;
        return (
          <li key={action.id} className="relative">
            <button
              type="button"
              onClick={() => onOpen(action)}
              className={cn(
                'flex w-full items-center gap-5 py-2.5 ps-5 pe-3 text-start transition-colors',
                'hover:bg-brand-50/70',
                late && 'bg-sev-critical/[0.045]',
              )}
            >
              <Rail action={action} now={now} />

              <div className="min-w-0 flex-1 max-w-3xl">
                <div className="flex items-baseline gap-2.5">
                  <span className="code shrink-0 text-[0.6875rem] text-ink-400">
                    <bdi>{action.reference.replace('ACT-2026-', '')}</bdi>
                  </span>
                  <p dir="auto" className="truncate text-sm font-medium text-ink-900">
                    {action.title}
                  </p>
                </div>
                {/* Every row gets this line, so the board has one rhythm
                    instead of some rows one line tall and some two. It leads
                    with what the action is about — the lot, the invoice, the
                    cold room — which is the first thing anyone asks.
                    Markers, not pills: three pills a row was the loudest
                    thing on a screen whose job is showing what is urgent. */}
                <p className="mt-0.5 flex items-center gap-3 text-[0.6875rem] text-ink-400">
                  {action.source_label ? (
                    <span className="code truncate">
                      <bdi>{action.source_label}</bdi>
                    </span>
                  ) : null}
                  {needsEvidence ? (
                    <span className="inline-flex shrink-0 items-center gap-1 text-ink-500">
                      <Paperclip className="size-3" aria-hidden />
                      {t('actions.needs_evidence')}
                    </span>
                  ) : null}
                  {action.reopened_count > 0 ? (
                    <span className="inline-flex shrink-0 items-center gap-1 text-sev-critical">
                      <RotateCcw className="size-3" aria-hidden />
                      <bdi>{t('actions.reopened', { count: action.reopened_count })}</bdi>
                    </span>
                  ) : null}
                </p>
              </div>

              <div className="hidden w-40 shrink-0 items-center gap-2 md:flex">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-ink-100 text-[0.625rem] font-semibold text-ink-600 uppercase">
                  <bdi>{initials(action.assigned_user_name)}</bdi>
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-xs text-ink-700">
                    <bdi>{action.assigned_user_name ?? t('actions.unassigned')}</bdi>
                  </span>
                  <span className="block truncate text-[0.6875rem] text-ink-400">
                    {t(`role.${action.assigned_role}`)}
                  </span>
                </span>
              </div>

              <div className="hidden w-28 shrink-0 items-center gap-1.5 lg:flex">
                <span
                  className={cn('size-1.5 shrink-0 rounded-full', STATUS_DOT[action.status])}
                  aria-hidden
                />
                <span className="truncate text-xs text-ink-600">
                  {t(`action_status.${action.status}`)}
                </span>
              </div>

              <div className="w-24 shrink-0 text-end">
                <Due action={action} now={now} />
              </div>

              <ChevronRight className="flip-rtl size-4 shrink-0 text-ink-300" aria-hidden />
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/* ------------------------------------------------------------------- page */

export function ActionCenterPage({ viewerRole = 'owner' as RoleKey }: { viewerRole?: RoleKey }) {
  const { t } = useTranslation();
  const [filters, setFilters] = useState<ActionFilters>(EMPTY_FILTERS);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // One clock for the whole render, so the strip, the rails and the panel
  // cannot disagree about what is late.
  const now = useMemo(() => Date.now(), []);

  // Every filter goes to the server. Filtering a fetched page instead would
  // make "3 critical" mean "3 critical among the twenty-five I happen to
  // have", which is a different and much less useful statement.
  const queueQuery = useQuery({
    queryKey: ['actions', 'queue', filters],
    queryFn: () =>
      api.get('/api/v1/actions', {
        page: 1,
        page_size: 100,
        role: filters.role ?? undefined,
        severity: filters.severity ?? undefined,
        mine: filters.mineOnly || undefined,
        open_only: filters.openOnly,
        overdue_only: filters.overdueOnly || undefined,
      }),
  });

  // Counted in the database over the whole scope, not over this page.
  const summaryQuery = useQuery({
    queryKey: ['actions', 'summary'],
    queryFn: () => api.get('/api/v1/actions/summary'),
  });

  // Severity counts come from the same source as the strip, so the filter
  // chips and the headline numbers cannot contradict each other.
  const severityQueries = useQuery({
    queryKey: ['actions', 'severity-counts', filters.openOnly],
    queryFn: async () => {
      const counts = await Promise.all(
        SEVERITY_ORDER.map((severity) =>
          api.get('/api/v1/actions', {
            page: 1,
            page_size: 1,
            severity,
            open_only: filters.openOnly,
          }),
        ),
      );
      return Object.fromEntries(
        SEVERITY_ORDER.map((severity, index) => [severity, (counts[index] as ApiActionPage).total]),
      ) as Record<Severity, number>;
    },
  });

  const rows = useMemo(
    () =>
      ((queueQuery.data as ApiActionPage | undefined)?.items ?? []).map((item) =>
        toAction(item as ApiAction),
      ),
    [queueQuery.data],
  );

  const apiSummary = summaryQuery.data as ApiActionSummary | undefined;
  const summary = {
    overdue: apiSummary?.overdue ?? 0,
    open: apiSummary?.open ?? 0,
    critical: apiSummary?.critical ?? 0,
    closedThisWeek: apiSummary?.closed_this_week ?? 0,
    awaitingReview: apiSummary?.awaiting_review ?? 0,
  };

  const visibleRoles = useMemo(
    () => ROLES.filter((role) => rolesVisibleTo(viewerRole).includes(role)),
    [viewerRole],
  );
  const severityCounts =
    (severityQueries.data as Record<Severity, number> | undefined) ??
    ({ critical: 0, high: 0, normal: 0, low: 0 } as Record<Severity, number>);

  const selected = rows.find((item) => item.id === selectedId) ?? null;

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

  return (
    <div className="space-y-4">
      <Strip summary={summary} />

      <section className="overflow-hidden rounded-(--radius-card) bg-white shadow-(--shadow-card)">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4 pb-3">
          <div>
            <h2 className="text-sm font-semibold text-ink-900">{t('actions.queue')}</h2>
            <p className="mt-0.5 text-xs text-ink-500">
              {t('actions.queue_hint', { count: rows.length })}
            </p>
          </div>
          <Button size="sm" variant="secondary" className="whitespace-nowrap">
            <Plus className="size-3.5" aria-hidden />
            {t('actions.report_error')}
          </Button>
        </div>

        <div className="border-b border-ink-100 px-5 pb-3">
          <FilterBar
            filters={filters}
            onChange={setFilters}
            counts={severityCounts}
            roles={visibleRoles}
          />
        </div>

        {rows.length === 0 ? (
          <div className="px-5 py-16 text-center">
            <p className="text-sm font-medium text-ink-700">{t('actions.empty_title')}</p>
            <p className="mx-auto mt-1 max-w-sm text-xs text-ink-500">{t('actions.empty_hint')}</p>
          </div>
        ) : (
          <Board actions={rows} now={now} onOpen={(a) => setSelectedId(a.id)} />
        )}
      </section>

      {selected ? (
        <ActionDetailPanel
          actionId={selected.id}
          viewerRole={viewerRole}
          now={now}
          onClose={() => setSelectedId(null)}
        />
      ) : null}
    </div>
  );
}
