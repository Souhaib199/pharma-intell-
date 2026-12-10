import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle, ChevronRight, Clock, Plus } from 'lucide-react';

import { cn } from '../../lib/cn';
import { duration, qty } from '../../lib/format';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  type Tone,
} from '../../components/ui/primitives';
import { ActionDetailPanel } from './ActionDetailPanel';
import {
  type Action,
  type ActionFilters,
  EMPTY_FILTERS,
  type RoleKey,
  SEVERITY_ORDER,
  SEVERITY_TONE,
  STATUS_TONE,
  type Severity,
  applyActionFilters,
  dueVerdict,
  inScope,
  isOverdue,
  rolesVisibleTo,
  sortQueue,
  summarise,
} from './action-data';
import { demoActions } from './demo-actions';

const ROLES: RoleKey[] = ['quality_pharmacist', 'comptable', 'order_desk', 'warehouse'];

/* ------------------------------------------------------------------- tiles */

function Tiles({
  summary,
}: {
  summary: { overdue: number; open: number; critical: number; closedThisWeek: number };
}) {
  const { t } = useTranslation();
  const tiles: { key: string; value: number; tone: string; icon?: typeof Clock }[] = [
    { key: 'tile_overdue', value: summary.overdue, tone: 'text-danger-700', icon: Clock },
    { key: 'tile_open', value: summary.open, tone: 'text-brand-700' },
    {
      key: 'tile_critical',
      value: summary.critical,
      tone: 'text-danger-700',
      icon: AlertTriangle,
    },
    { key: 'tile_closed_week', value: summary.closedThisWeek, tone: 'text-accent-700' },
  ];
  return (
    <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
      {tiles.map((tile) => {
        const Icon = tile.icon;
        return (
          <Card key={tile.key} className="px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-[0.6875rem] font-medium text-ink-500">
              {Icon ? <Icon className="size-3 shrink-0" aria-hidden /> : null}
              <span className="truncate">{t(`actions.${tile.key}`)}</span>
            </p>
            <p className={cn('mt-0.5 text-2xl font-semibold tabular-nums', tile.tone)}>
              {qty(tile.value)}
            </p>
          </Card>
        );
      })}
    </div>
  );
}

/* ----------------------------------------------------------------- filters */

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
        'h-7 rounded-full px-3 text-xs font-medium whitespace-nowrap transition-colors',
        active
          ? 'bg-brand-600 text-white'
          : 'bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50',
      )}
    >
      {children}
    </button>
  );
}

function FilterBar({
  filters,
  onChange,
  overdueCount,
  roles,
}: {
  filters: ActionFilters;
  onChange: (next: ActionFilters) => void;
  overdueCount: number;
  /** Only the queues this viewer can see. Offering a filter that can only
      ever return nothing teaches people the filters are broken. */
  roles: RoleKey[];
}) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Chip
        active={filters.overdueOnly}
        onClick={() => onChange({ ...filters, overdueOnly: !filters.overdueOnly })}
      >
        <span className="inline-flex items-center gap-1.5">
          <Clock className="size-3" aria-hidden />
          {t('actions.filter_overdue_only')}
          <span className="tabular-nums opacity-80">
            <bdi>{qty(overdueCount)}</bdi>
          </span>
        </span>
      </Chip>
      <Chip
        active={filters.mineOnly}
        onClick={() => onChange({ ...filters, mineOnly: !filters.mineOnly })}
      >
        {t('actions.filter_mine')}
      </Chip>
      <Chip
        active={filters.openOnly}
        onClick={() => onChange({ ...filters, openOnly: !filters.openOnly })}
      >
        {t('actions.filter_open_only')}
      </Chip>
      <span className="mx-1 h-5 w-px bg-ink-200" aria-hidden />
      {roles.map((role) => (
        <Chip
          key={role}
          active={filters.role === role}
          onClick={() => onChange({ ...filters, role: filters.role === role ? null : role })}
        >
          {t(`role.${role}`)}
        </Chip>
      ))}
      <span className="mx-1 h-5 w-px bg-ink-200" aria-hidden />
      {SEVERITY_ORDER.map((severity: Severity) => (
        <Chip
          key={severity}
          active={filters.severity === severity}
          onClick={() =>
            onChange({ ...filters, severity: filters.severity === severity ? null : severity })
          }
        >
          {t(`severity.${severity}`)}
        </Chip>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------- table */

function DueCell({ action, now }: { action: Action; now: number }) {
  const { t } = useTranslation();
  const verdict = dueVerdict(action, now);
  if (verdict.kind === 'none' || verdict.kind === 'done') {
    return (
      <span className="text-xs text-ink-400">
        {verdict.kind === 'none' ? t('actions.no_due') : '\u2014'}
      </span>
    );
  }
  const late = verdict.kind === 'late';
  return (
    <span
      className={cn(
        'text-xs tabular-nums whitespace-nowrap',
        late ? 'font-semibold text-danger-700' : 'text-ink-600',
      )}
    >
      <bdi>
        {late
          ? t('actions.late_by', { value: duration(verdict.ms) })
          : t('actions.due_in', { value: duration(verdict.ms) })}
      </bdi>
    </span>
  );
}

function QueueTable({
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
    // Wide enough that no cell has to crush: the pane scrolls instead.
    <div className="overflow-x-auto">
      <table className="w-full min-w-[56rem] text-start">
        <thead>
          <tr className="border-b border-ink-100 text-start text-[0.6875rem] text-ink-500">
            <th className="px-4 py-2 text-start font-medium">{t('actions.col_reference')}</th>
            <th className="px-4 py-2 text-start font-medium">{t('actions.col_action')}</th>
            <th className="px-4 py-2 text-start font-medium">{t('actions.col_owner')}</th>
            <th className="px-4 py-2 text-start font-medium">{t('actions.col_due')}</th>
            <th className="px-4 py-2 text-start font-medium">{t('actions.col_status')}</th>
            <th className="w-10 px-2 py-2" />
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-100">
          {actions.map((action) => {
            const late = isOverdue(action, now);
            return (
              <tr
                key={action.id}
                onClick={() => onOpen(action)}
                className={cn(
                  'cursor-pointer align-top hover:bg-brand-50/60',
                  late && 'bg-danger-100/35',
                )}
              >
                <td className="px-4 py-2.5">
                  <span className="text-[0.6875rem] text-ink-500 tabular-nums whitespace-nowrap">
                    <bdi>{action.reference}</bdi>
                  </span>
                </td>
                <td className="max-w-[26rem] px-4 py-2.5">
                  <div className="flex items-start gap-2">
                    {/* A coloured dot, not colour alone: the badge beside it
                        names the severity in words. */}
                    <span
                      className={cn(
                        'mt-1.5 size-1.5 shrink-0 rounded-full',
                        action.severity === 'critical' && 'bg-danger-500',
                        action.severity === 'high' && 'bg-warn-500',
                        action.severity === 'normal' && 'bg-brand-600',
                        action.severity === 'low' && 'bg-ink-300',
                      )}
                      aria-hidden
                    />
                    <div className="min-w-0">
                      {/* dir="auto" takes direction from the first strong
                          character. Without it a French title that opens with
                          a figure — "1 120 boites a moins de 90 jours" — has
                          that figure pushed to the far end of an RTL row. */}
                      <p dir="auto" className="text-[0.8125rem] font-medium text-ink-900">
                        {action.title}
                      </p>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        <Badge tone={SEVERITY_TONE[action.severity]}>
                          {t(`severity.${action.severity}`)}
                        </Badge>
                        {action.requires_evidence && action.evidence.length === 0 ? (
                          <Badge tone="warn">{t('actions.verb_evidence')}</Badge>
                        ) : null}
                        {action.reopened_count > 0 ? (
                          <Badge tone="danger">
                            <bdi>{t('actions.reopened', { count: action.reopened_count })}</bdi>
                          </Badge>
                        ) : null}
                      </div>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-2.5">
                  <p className="text-xs whitespace-nowrap text-ink-700">
                    {t(`role.${action.assigned_role}`)}
                  </p>
                  <p dir="auto" className="mt-0.5 text-[0.6875rem] whitespace-nowrap text-ink-500">
                    {action.assigned_user_name ?? '—'}
                  </p>
                </td>
                <td className="px-4 py-2.5">
                  <DueCell action={action} now={now} />
                </td>
                <td className="px-4 py-2.5">
                  <Badge tone={STATUS_TONE[action.status] as Tone}>
                    {t(`action_status.${action.status}`)}
                  </Badge>
                </td>
                <td className="px-2 py-2.5 text-center">
                  <ChevronRight className="flip-rtl inline size-4 text-ink-300" aria-hidden />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/* -------------------------------------------------------------------- page */

export function ActionCenterPage({ viewerRole = 'owner' as RoleKey }: { viewerRole?: RoleKey }) {
  const { t } = useTranslation();
  const [filters, setFilters] = useState<ActionFilters>(EMPTY_FILTERS);
  const [selected, setSelected] = useState<Action | null>(null);

  // One clock for the whole render, so the tile count, the row highlight and
  // the panel cannot disagree about what is late.
  const now = useMemo(() => Date.now(), []);
  const all = useMemo(() => demoActions(), []);
  const viewer = useMemo(() => ({ name: 'Karim Hadji' }), []);

  // Scope first, then count. The API drops out-of-function rows inside the
  // query, so the tiles and the table have to be built from the same scoped
  // set or this screen will report numbers the server never returns.
  const visible = useMemo(() => all.filter((a) => inScope(a, viewerRole)), [all, viewerRole]);
  const visibleRoles = useMemo(
    () => ROLES.filter((role) => rolesVisibleTo(viewerRole).includes(role)),
    [viewerRole],
  );
  const summary = useMemo(() => summarise(visible, now), [visible, now]);
  const rows = useMemo(
    () => sortQueue(applyActionFilters(visible, filters, now, viewer), now),
    [visible, filters, now, viewer],
  );

  return (
    <div className="space-y-4">
      <Tiles summary={summary} />

      <Card>
        <CardHeader
          title={t('actions.queue')}
          hint={t('actions.queue_hint', { count: rows.length })}
          action={
            <Button size="sm" variant="secondary" className="whitespace-nowrap">
              <Plus className="size-3.5" aria-hidden />
              {t('actions.report_error')}
            </Button>
          }
        />
        <div className="border-b border-ink-100 px-4 py-2.5">
          <FilterBar
            filters={filters}
            onChange={setFilters}
            overdueCount={summary.overdue}
            roles={visibleRoles}
          />
        </div>
        {rows.length === 0 ? (
          <EmptyState title={t('actions.empty_title')} hint={t('actions.empty_hint')} />
        ) : (
          <QueueTable actions={rows} now={now} onOpen={setSelected} />
        )}
      </Card>

      {selected ? (
        <ActionDetailPanel
          action={selected}
          viewerRole={viewerRole}
          now={now}
          onClose={() => setSelected(null)}
        />
      ) : null}
    </div>
  );
}
