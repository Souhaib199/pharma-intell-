import { useTranslation } from 'react-i18next';

import { cn } from '../../lib/cn';
import { Field, Input } from '../../components/ui/primitives';
import { SELECT } from '../products/ProductForm';
import type { Draft, FieldSpec } from './party-data';

/** The inputs for a list of fields. Codes fixed by the server are asked for only when adding. */
export function PartyFields({
  fields,
  draft,
  set,
  creating,
}: {
  fields: readonly FieldSpec[];
  draft: Draft;
  set: (change: Draft) => void;
  creating: boolean;
}) {
  const { t } = useTranslation();
  return (
    <>
      {fields
        .filter((field) => creating || !field.createOnly)
        .map((field) => (
          <div key={field.key} className={cn(field.wide && 'sm:col-span-2')}>
            <Field label={t(field.label)} required={field.required}>
              <Input
                name={field.key}
                type={field.type ?? 'text'}
                dir={field.ltr ? 'ltr' : 'auto'}
                maxLength={field.max}
                className={cn(field.upper && 'uppercase')}
                value={draft[field.key] ?? ''}
                onChange={(event) => set({ [field.key]: event.target.value })}
              />
            </Field>
          </div>
        ))}
    </>
  );
}

export function StatusField({
  value,
  statuses,
  set,
}: {
  value: string;
  statuses: readonly string[];
  set: (status: string) => void;
}) {
  const { t } = useTranslation();
  return (
    <Field label={t('parties.status')}>
      <select className={SELECT} value={value} onChange={(event) => set(event.target.value)}>
        {statuses.map((status) => (
          <option key={status} value={status}>
            {t(`parties.status_${status}`)}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function Fact({
  label,
  value,
  ltr,
}: {
  label: string;
  value?: string | null;
  ltr?: boolean;
}) {
  return (
    <div className="min-w-0">
      <dt className="text-ink-500">{label}</dt>
      <dd className="break-words text-ink-900" dir={ltr ? 'ltr' : 'auto'}>
        {value || '—'}
      </dd>
    </div>
  );
}

export function FactList({
  fields,
  record,
}: {
  fields: readonly FieldSpec[];
  record: Record<string, unknown>;
}) {
  const { t } = useTranslation();
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 p-4 text-xs sm:grid-cols-3 lg:grid-cols-4">
      {fields.map((field) => (
        <Fact
          key={field.key}
          label={t(field.label)}
          value={typeof record[field.key] === 'string' ? (record[field.key] as string) : null}
          ltr={field.ltr}
        />
      ))}
    </dl>
  );
}
