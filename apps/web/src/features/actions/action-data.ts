/**
 * The Action Center's client-side model.
 *
 * Shapes mirror the API's ActionDetail so swapping the demo rows for a fetch
 * is a one-line change in the page, not a rewrite of the table.
 *
 * The authority rules are duplicated here *on purpose*, and they are not the
 * enforcement: the service refuses an illegal transition and the router
 * refuses an out-of-function one. These exist so a button that would be
 * refused is never offered, which is a different job from security.
 */

import type { Tone } from '../../components/ui/primitives';

export type Severity = 'low' | 'normal' | 'high' | 'critical';

export type ActionStatus =
  'open' | 'assigned' | 'acknowledged' | 'in_progress' | 'pending_review' | 'closed' | 'rejected';

export type RoleKey =
  'owner' | 'quality_pharmacist' | 'comptable' | 'order_desk' | 'warehouse' | 'auditor';

export type Transition = {
  sequence: number;
  from_status: ActionStatus | null;
  to_status: ActionStatus;
  actor_name: string | null;
  reason: string | null;
  occurred_at: string;
};

export type Evidence = {
  id: string;
  label: string;
  note: string | null;
  submitted_by: string | null;
  created_at: string;
};

export type Action = {
  id: string;
  reference: string;
  trigger_code: string;
  severity: Severity;
  title: string;
  description: string | null;
  source_label: string | null;
  assigned_role: RoleKey;
  assigned_user_name: string | null;
  status: ActionStatus;
  due_at: string | null;
  closed_at: string | null;
  requires_evidence: boolean;
  reopened_count: number;
  excused_minutes: number;
  created_at: string;
  transitions: Transition[];
  evidence: Evidence[];
};

/* ------------------------------------------------------------------- tones */

export const SEVERITY_TONE: Record<Severity, Tone> = {
  low: 'neutral',
  normal: 'brand',
  high: 'warn',
  critical: 'danger',
};

export const STATUS_TONE: Record<ActionStatus, Tone> = {
  open: 'warn',
  assigned: 'brand',
  acknowledged: 'brand',
  in_progress: 'brand',
  pending_review: 'warn',
  closed: 'success',
  rejected: 'neutral',
};

export const SEVERITY_ORDER: Severity[] = ['critical', 'high', 'normal', 'low'];

const TERMINAL: ActionStatus[] = ['closed', 'rejected'];

export function isOpen(action: Action): boolean {
  return !TERMINAL.includes(action.status);
}

/** Overdue is computed, never read from a status, exactly as the API does it. */
export function isOverdue(action: Action, now: number): boolean {
  if (!action.due_at || action.closed_at) return false;
  return new Date(action.due_at).getTime() < now;
}

/* ----------------------------------------------------------------- filters */

export type ActionFilters = {
  role: RoleKey | null;
  severity: Severity | null;
  overdueOnly: boolean;
  mineOnly: boolean;
  /** Finished work is hidden by default, as the API hides it: a queue is
      what is left to do. Turning it off is how you review what was closed. */
  openOnly: boolean;
};

export const EMPTY_FILTERS: ActionFilters = {
  role: null,
  severity: null,
  overdueOnly: false,
  mineOnly: false,
  openOnly: true,
};

export function applyActionFilters(
  actions: Action[],
  filters: ActionFilters,
  now: number,
  viewer: { name: string },
): Action[] {
  return actions.filter((action) => {
    if (filters.openOnly && !isOpen(action)) return false;
    if (filters.role && action.assigned_role !== filters.role) return false;
    if (filters.severity && action.severity !== filters.severity) return false;
    if (filters.overdueOnly && !isOverdue(action, now)) return false;
    if (filters.mineOnly && action.assigned_user_name !== viewer.name) return false;
    return true;
  });
}

/**
 * Overdue first, then severity, then the oldest due date.
 *
 * Same order the API uses. Sorting by creation date would bury a cold-room
 * excursion under a week of reorder reminders.
 */
export function sortQueue(actions: Action[], now: number): Action[] {
  return [...actions].sort((a, b) => {
    const late = Number(isOverdue(b, now)) - Number(isOverdue(a, now));
    if (late !== 0) return late;
    const sev = SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity);
    if (sev !== 0) return sev;
    const dueA = a.due_at ? new Date(a.due_at).getTime() : Number.MAX_SAFE_INTEGER;
    const dueB = b.due_at ? new Date(b.due_at).getTime() : Number.MAX_SAFE_INTEGER;
    return dueA - dueB;
  });
}

export function summarise(actions: Action[], now: number) {
  const weekAgo = now - 7 * 86_400_000;
  return {
    overdue: actions.filter((a) => isOverdue(a, now)).length,
    open: actions.filter(isOpen).length,
    critical: actions.filter((a) => isOpen(a) && a.severity === 'critical').length,
    closedThisWeek: actions.filter((a) => a.closed_at && new Date(a.closed_at).getTime() >= weekAgo)
      .length,
    awaitingReview: actions.filter((a) => a.status === 'pending_review').length,
  };
}

/* --------------------------------------------------------------- authority */

export type Verb =
  'acknowledge' | 'start' | 'submit' | 'close' | 'reject' | 'reopen' | 'excuse' | 'evidence';

/** Mirrors the role templates: who holds actions.work and actions.review. */
const CAN_WORK: RoleKey[] = ['quality_pharmacist', 'comptable', 'order_desk', 'warehouse'];
const CAN_REVIEW: RoleKey[] = ['owner', 'quality_pharmacist', 'comptable'];

/** Mirrors ROLE_NOTIFICATION_PERMISSION: whose function an action belongs to. */
const SCOPE: Record<RoleKey, RoleKey[]> = {
  quality_pharmacist: ['owner', 'auditor', 'quality_pharmacist', 'warehouse'],
  warehouse: ['owner', 'auditor', 'quality_pharmacist', 'comptable', 'order_desk', 'warehouse'],
  comptable: ['owner', 'auditor', 'comptable'],
  order_desk: ['owner', 'auditor', 'comptable', 'order_desk'],
  owner: ['owner', 'auditor'],
  auditor: ['owner', 'auditor'],
};

export function inScope(action: Action, viewerRole: RoleKey): boolean {
  return SCOPE[action.assigned_role].includes(viewerRole);
}

/** Which queues a viewer may see at all, for scoping the filter chips. */
export function rolesVisibleTo(viewerRole: RoleKey): RoleKey[] {
  return (Object.keys(SCOPE) as RoleKey[]).filter((role) => SCOPE[role].includes(viewerRole));
}

/** The verbs worth offering: legal for the status *and* allowed for the role. */
export function availableVerbs(action: Action, viewerRole: RoleKey): Verb[] {
  if (!inScope(action, viewerRole)) return [];
  const work = CAN_WORK.includes(viewerRole);
  const review = CAN_REVIEW.includes(viewerRole);
  const verbs: Verb[] = [];

  switch (action.status) {
    case 'open':
    case 'assigned':
      if (work) verbs.push('acknowledge');
      break;
    case 'acknowledged':
      if (work) verbs.push('start');
      break;
    case 'in_progress':
      if (work) verbs.push('evidence', 'submit');
      break;
    case 'pending_review':
      if (review) verbs.push('close');
      break;
    case 'closed':
    case 'rejected':
      if (review) verbs.push('reopen');
      return verbs;
  }
  if (review) {
    verbs.push('reject');
    if (action.due_at) verbs.push('excuse');
  }
  return verbs;
}

/**
 * Why a verb is unavailable, so the screen explains instead of going blank.
 * An owner looking at work in progress should read "your account reviews, it
 * does not do the work" rather than see nothing to press.
 */
export function withheldReason(action: Action, viewerRole: RoleKey): string | null {
  if (!inScope(action, viewerRole)) return 'actions.guard_not_yours';
  if (availableVerbs(action, viewerRole).length > 0) return null;
  if (viewerRole === 'auditor') return 'actions.guard_read_only';
  if (viewerRole === 'owner') return 'actions.guard_owner_review';
  if (action.status === 'pending_review') return 'actions.guard_no_review';
  return null;
}

/**
 * Work verbs the role is barred from, for a hint beside the buttons it does
 * get. An owner looking at work in progress can reject it and excuse the
 * delay, but not submit it, and the screen should say which.
 */
export function cannotWork(viewerRole: RoleKey): boolean {
  return !CAN_WORK.includes(viewerRole);
}

/**
 * What the due column should say.
 *
 * Shared by the row and the panel so they cannot disagree. The case that
 * forced it out into one place: a closed action whose due date has passed is
 * not overdue, and naively falling through to "due in X" renders a deadline
 * two days gone as two days away.
 */
export type DueVerdict =
  { kind: 'none' } | { kind: 'done' } | { kind: 'late'; ms: number } | { kind: 'due'; ms: number };

export function dueVerdict(action: Action, now: number): DueVerdict {
  if (!action.due_at) return { kind: 'none' };
  if (action.closed_at) return { kind: 'done' };
  const delta = new Date(action.due_at).getTime() - now;
  return delta < 0 ? { kind: 'late', ms: -delta } : { kind: 'due', ms: delta };
}

/**
 * How much of an action's window has been spent, from raised to due.
 *
 * 0 means just detected, 1 means due this instant, above 1 means late.
 * This drives the rail at the start of each row: the rail is the severity
 * colour *and* the clock, so a queue can be read at a glance without a
 * second column of progress bars competing with the text.
 */
export function elapsedFraction(action: Action, now: number): number {
  if (!action.due_at) return 0;
  const from = new Date(action.created_at).getTime();
  const to = new Date(action.due_at).getTime();
  if (to <= from) return 1;
  return Math.max(0, (now - from) / (to - from));
}

export const SEVERITY_RAIL: Record<Severity, string> = {
  critical: 'bg-sev-critical',
  high: 'bg-sev-high',
  normal: 'bg-sev-normal',
  low: 'bg-sev-low',
};
