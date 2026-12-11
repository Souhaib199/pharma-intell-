import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import { Button, Field, Input } from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import { SELECT } from '../products/ProductForm';

/** The tests the screen can name; the server keeps whatever text it is sent. */
export const TEST_TYPES = ['appearance', 'identity', 'cold_chain'] as const;
/** The papers the screen can name. */
export const CERTIFICATE_TYPES = ['analysis', 'cold_chain'] as const;
/** What the document store accepts; anything else is refused on arrival. */
export const CERTIFICATE_FILES = 'application/pdf,image/png,image/jpeg';

/** Today on the reader's own calendar, as the date fields write it. */
export function todayIso(now = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

function Failure({ error }: { error: unknown }) {
  const { t } = useTranslation();
  if (!error) return null;
  return (
    <p role="alert" dir="auto" className="text-xs text-danger-700">
      {signInErrorMessage(error, t)}
    </p>
  );
}

/**
 * Opens an inspection on a lot under review. It starts pending: the result
 * is recorded on its own line once the test is done, which may be days later
 * when a laboratory runs it.
 */
export function AddInspection({
  batchId,
  onDone,
  onCancel,
}: {
  batchId: string;
  onDone: () => Promise<void> | void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [testType, setTestType] = useState<string>(TEST_TYPES[0]);
  const [testDate, setTestDate] = useState(todayIso());
  const [reference, setReference] = useState('');

  const save = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/quality/batches/${batchId}/inspections`, {
        test_type: testType,
        test_date: testDate,
        laboratory_reference: reference.trim() || null,
      }),
    onSuccess: async () => {
      await onDone();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (testDate) save.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-3 border-b border-ink-100 bg-ink-50 px-5 py-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t('quality.test_type')} required>
          <select
            className={SELECT}
            value={testType}
            onChange={(event) => setTestType(event.target.value)}
          >
            {TEST_TYPES.map((value) => (
              <option key={value} value={value}>
                {t(`quality.test_${value}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('quality.test_date')} required>
          <Input
            type="date"
            value={testDate}
            max={todayIso()}
            onChange={(event) => setTestDate(event.target.value)}
          />
        </Field>
      </div>
      <Field label={t('quality.lab_reference')}>
        <Input
          dir="auto"
          value={reference}
          maxLength={120}
          onChange={(event) => setReference(event.target.value)}
        />
      </Field>
      <Failure error={save.error} />
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" size="sm" variant="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" size="sm" loading={save.isPending} disabled={!testDate}>
          {t('quality.add_inspection')}
        </Button>
      </div>
    </form>
  );
}

/** The result of a pending inspection: passed or failed, with what was seen. */
export function InspectionResult({
  inspectionId,
  onDone,
}: {
  inspectionId: string;
  onDone: () => Promise<void> | void;
}) {
  const { t } = useTranslation();
  const [summary, setSummary] = useState('');

  const record = useMutation({
    mutationFn: (status: 'passed' | 'failed') =>
      api.post(`/api/v1/quality/inspections/${inspectionId}/complete`, {
        status,
        result_summary: summary.trim() || null,
      }),
    onSuccess: async () => {
      await onDone();
    },
  });

  return (
    <div className="mt-2 space-y-2">
      <Input
        dir="auto"
        value={summary}
        maxLength={1000}
        placeholder={t('quality.result_note')}
        aria-label={t('quality.result_note')}
        onChange={(event) => setSummary(event.target.value)}
      />
      <Failure error={record.error} />
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          size="sm"
          variant="success"
          disabled={record.isPending}
          onClick={() => record.mutate('passed')}
        >
          {t('quality.mark_passed')}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={record.isPending}
          onClick={() => record.mutate('failed')}
        >
          {t('quality.mark_failed')}
        </Button>
      </div>
    </div>
  );
}

/** Attaches the manufacturer's or laboratory's paper to the lot. */
export function UploadCertificate({
  batchId,
  onDone,
  onCancel,
}: {
  batchId: string;
  onDone: () => Promise<void> | void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [certificateType, setCertificateType] = useState<string>(CERTIFICATE_TYPES[0]);
  const [issuer, setIssuer] = useState('');
  const [number, setNumber] = useState('');
  const [issued, setIssued] = useState('');
  const [expires, setExpires] = useState('');
  const [file, setFile] = useState<File | null>(null);

  const ready = Boolean(issuer.trim() && issued && file);

  const save = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append('certificate_type', certificateType);
      form.append('issuing_entity', issuer.trim());
      form.append('issue_date', issued);
      if (number.trim()) form.append('certificate_number', number.trim());
      if (expires) form.append('expiry_date', expires);
      form.append('document', file!);
      return api.upload(`/api/v1/quality/batches/${batchId}/certificates`, form);
    },
    onSuccess: async () => {
      await onDone();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready) save.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-3 border-b border-ink-100 bg-ink-50 px-5 py-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t('quality.certificate_type')} required>
          <select
            className={SELECT}
            value={certificateType}
            onChange={(event) => setCertificateType(event.target.value)}
          >
            {CERTIFICATE_TYPES.map((value) => (
              <option key={value} value={value}>
                {t(`quality.cert_${value}`)}
              </option>
            ))}
          </select>
        </Field>
        <Field label={t('quality.issuer')} required>
          <Input
            dir="auto"
            value={issuer}
            maxLength={255}
            onChange={(event) => setIssuer(event.target.value)}
          />
        </Field>
        <Field label={t('quality.certificate_number')}>
          <Input
            dir="auto"
            value={number}
            maxLength={120}
            onChange={(event) => setNumber(event.target.value)}
          />
        </Field>
        <Field label={t('quality.issued_on')} required>
          <Input type="date" value={issued} onChange={(event) => setIssued(event.target.value)} />
        </Field>
        <Field label={t('quality.valid_until')}>
          <Input type="date" value={expires} onChange={(event) => setExpires(event.target.value)} />
        </Field>
        <Field label={t('quality.certificate_file')} required>
          <Input
            type="file"
            accept={CERTIFICATE_FILES}
            className="h-auto py-1.5 text-xs"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </Field>
      </div>
      <p className="text-xs text-ink-500">{t('quality.certificate_file_hint')}</p>
      <Failure error={save.error} />
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" size="sm" variant="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
          {t('quality.upload_certificate')}
        </Button>
      </div>
    </form>
  );
}
