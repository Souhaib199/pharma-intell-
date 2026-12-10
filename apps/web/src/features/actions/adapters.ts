import type { Action, ActionStatus, Evidence, RoleKey, Severity, Transition } from './action-data';

/**
 * The action payloads, in the shape the server sends them.
 *
 * Names arrive resolved: the server joins the owner and the source once per
 * queue rather than leaving the browser to chase a UUID per row.
 */

export type ApiAction = {
  id: string;
  reference: string;
  trigger_code: string;
  severity: string;
  title: string;
  description: string | null;
  source_type: string | null;
  source_id: string | null;
  source_label: string | null;
  assigned_role: string;
  assigned_user_id: string | null;
  assigned_user_name: string | null;
  status: string;
  due_at: string | null;
  closed_at: string | null;
  requires_evidence: boolean;
  reopened_count: number;
  excused_minutes: number;
  created_at: string;
  is_overdue: boolean;
};

export type ApiActionDetail = ApiAction & {
  transitions: {
    sequence: number;
    from_status: string | null;
    to_status: string;
    actor_id: string | null;
    actor_name: string | null;
    reason: string | null;
    occurred_at: string;
  }[];
  evidence: {
    id: string;
    document_id: string | null;
    note: string | null;
    submitted_by: string | null;
    submitted_by_name: string | null;
    created_at: string;
  }[];
};

export type ApiActionPage = {
  items: ApiAction[];
  page: number;
  page_size: number;
  total: number;
  overdue_count: number;
};

export type ApiActionSummary = {
  open: number;
  overdue: number;
  critical: number;
  awaiting_review: number;
  closed_this_week: number;
};

const SEVERITIES: Severity[] = ['low', 'normal', 'high', 'critical'];
const STATUSES: ActionStatus[] = [
  'open',
  'assigned',
  'acknowledged',
  'in_progress',
  'pending_review',
  'closed',
  'rejected',
];
const ROLES: RoleKey[] = [
  'owner',
  'quality_pharmacist',
  'comptable',
  'order_desk',
  'warehouse',
  'auditor',
];

function oneOf<T extends string>(allowed: T[], value: string, fallback: T): T {
  return (allowed as string[]).includes(value) ? (value as T) : fallback;
}

export function toAction(raw: ApiAction): Action {
  return {
    id: raw.id,
    reference: raw.reference,
    trigger_code: raw.trigger_code,
    // An unknown severity is treated as the most serious rather than the
    // least: a newer server grading something above "critical" should not
    // land at the bottom of an older client's queue.
    severity: oneOf(SEVERITIES, raw.severity, 'critical'),
    title: raw.title,
    description: raw.description,
    source_label: raw.source_label,
    assigned_role: oneOf(ROLES, raw.assigned_role, 'auditor'),
    assigned_user_name: raw.assigned_user_name,
    status: oneOf(STATUSES, raw.status, 'open'),
    due_at: raw.due_at,
    closed_at: raw.closed_at,
    requires_evidence: raw.requires_evidence,
    reopened_count: raw.reopened_count,
    excused_minutes: raw.excused_minutes,
    created_at: raw.created_at,
    transitions: [],
    evidence: [],
  };
}

export function toTransition(raw: ApiActionDetail['transitions'][number]): Transition {
  return {
    sequence: raw.sequence,
    from_status: raw.from_status as Transition['from_status'],
    to_status: raw.to_status as Transition['to_status'],
    actor_name: raw.actor_name,
    reason: raw.reason,
    occurred_at: raw.occurred_at,
  };
}

export function toEvidence(raw: ApiActionDetail['evidence'][number]): Evidence {
  return {
    id: raw.id,
    // The screen shows what was attached; a document id is not a label, so
    // an attachment with no note is named generically rather than by uuid.
    label: raw.note ? raw.note.slice(0, 60) : raw.document_id ? 'document' : '—',
    note: raw.note,
    submitted_by: raw.submitted_by_name,
    created_at: raw.created_at,
  };
}

export function toActionDetail(raw: ApiActionDetail): Action {
  return {
    ...toAction(raw),
    transitions: raw.transitions.map(toTransition),
    evidence: raw.evidence.map(toEvidence),
  };
}
