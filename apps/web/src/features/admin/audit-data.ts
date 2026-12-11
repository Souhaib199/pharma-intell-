import type { TFunction } from 'i18next';

/** One recorded change, as the server returns it. Values never include secrets. */
export type ApiAuditEvent = {
  id: string;
  actor_user_id: string;
  action_code: string;
  target_type: string;
  target_id: string | null;
  occurred_at: string;
  metadata: Record<string, string>;
};

export type AuditFilter = { actor: string; from: string; to: string };

export const EMPTY_FILTER: AuditFilter = { actor: '', from: '', to: '' };

/**
 * The query for one page. Dates are whole days in the reader's own clock:
 * "to" includes the whole of that day.
 */
export function auditQuery(filter: AuditFilter, page: number, pageSize: number) {
  const query: Record<string, string | number> = { page, page_size: pageSize };
  if (filter.actor) query.actor_user_id = filter.actor;
  if (filter.from) query.occurred_from = new Date(`${filter.from}T00:00:00`).toISOString();
  if (filter.to) {
    const end = new Date(`${filter.to}T00:00:00`);
    end.setDate(end.getDate() + 1);
    query.occurred_to = end.toISOString();
  }
  return query;
}

/**
 * "warehouse.created" in the reader's language. The subject and the verb are
 * translated separately; when either has no translation the code shows as
 * itself, so a new kind of event is never hidden.
 */
export function actionLabel(code: string, t: TFunction): string {
  const dot = code.indexOf('.');
  if (dot < 0) return code;
  const subject = t(`audit.subject_${code.slice(0, dot)}`, { defaultValue: '' });
  const verb = t(`audit.verb_${code.slice(dot + 1)}`, { defaultValue: '' });
  return subject && verb ? `${subject} · ${verb}` : code;
}

/** The extra details recorded with an event, in a stable order. */
export function metadataEntries(metadata: Record<string, string>): [string, string][] {
  return Object.entries(metadata).sort(([a], [b]) => a.localeCompare(b));
}
