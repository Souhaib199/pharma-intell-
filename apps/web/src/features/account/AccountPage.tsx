import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, ShieldCheck, Smartphone } from 'lucide-react';

import { api } from '../../lib/api/client';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import { PASSWORD_MIN_LENGTH } from '../admin/admin-data';
import { useSession } from '../auth/AuthProvider';
import { fullName } from '../auth/session';
import {
  EMPTY_PASSWORD,
  type MfaEnrolment,
  type MfaStatus,
  type PasswordDraft,
  accountErrorMessage,
  cleanCode,
  groupSecret,
  passwordProblem,
} from './account-data';

function Note({ failure, done }: { failure: string | null; done: string | null }) {
  if (failure) {
    return (
      <p role="alert" dir="auto" className="text-xs text-danger-700">
        {failure}
      </p>
    );
  }
  return done ? (
    <p role="status" className="text-xs text-accent-700">
      {done}
    </p>
  ) : null;
}

function Details() {
  const { t } = useTranslation();
  const session = useSession();
  if (!session) return null;
  return (
    <Card>
      <CardHeader title={t('account.details_title')} hint={t('account.details_hint')} />
      <dl className="grid gap-4 p-4 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-xs font-medium text-ink-600">{t('account.name')}</dt>
          <dd className="mt-1 text-ink-900" dir="auto">
            {fullName(session)}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-ink-600">{t('auth.email')}</dt>
          <dd className="mt-1 break-all text-ink-900" dir="ltr">
            {session.email}
          </dd>
        </div>
      </dl>
    </Card>
  );
}

function PasswordForm() {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<PasswordDraft>(EMPTY_PASSWORD);
  const [failure, setFailure] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const problem = passwordProblem(draft);
  // Only complain once there is something to complain about, and beside the
  // box it is about: a short password as it is typed, a mismatch once the
  // repeat has been started.
  const shortError =
    problem === 'account.password_short' ? t(problem, { count: PASSWORD_MIN_LENGTH }) : undefined;
  const repeatError =
    draft.repeat !== '' &&
    (problem === 'account.password_mismatch' || problem === 'account.password_same')
      ? t(problem)
      : undefined;
  const set = (change: Partial<PasswordDraft>) => {
    setDone(null);
    setFailure(null);
    setDraft({ ...draft, ...change });
  };

  const change = useMutation({
    mutationFn: () =>
      api.post<{ other_sessions_closed: number }>('/api/v1/auth/password', {
        current_password: draft.current,
        new_password: draft.next,
      }),
    onSuccess: (result) => {
      setDraft(EMPTY_PASSWORD);
      setDone(t('account.password_changed', { count: result.other_sessions_closed }));
    },
    onError: (error) => setFailure(accountErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader
        title={t('account.password_title')}
        hint={t('account.password_hint', { count: PASSWORD_MIN_LENGTH })}
      />
      <form
        className="grid gap-4 p-4 sm:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (!problem) change.mutate();
        }}
      >
        <Field label={t('account.current_password')} required>
          <Input
            type="password"
            autoComplete="current-password"
            value={draft.current}
            onChange={(e) => set({ current: e.target.value })}
          />
        </Field>
        <Field label={t('account.new_password')} required error={shortError}>
          <Input
            type="password"
            autoComplete="new-password"
            value={draft.next}
            onChange={(e) => set({ next: e.target.value })}
          />
        </Field>
        <Field label={t('account.repeat_password')} required error={repeatError}>
          <Input
            type="password"
            autoComplete="new-password"
            value={draft.repeat}
            onChange={(e) => set({ repeat: e.target.value })}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
          <Button type="submit" size="sm" loading={change.isPending} disabled={Boolean(problem)}>
            <KeyRound className="size-3.5" aria-hidden />
            {t('account.change_password')}
          </Button>
          <Note failure={failure} done={done} />
        </div>
      </form>
    </Card>
  );
}

function CodeInput({
  value,
  onChange,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
}) {
  return (
    <Field label={label} required>
      <Input
        dir="ltr"
        inputMode="text"
        autoComplete="one-time-code"
        maxLength={32}
        className="max-w-48 font-mono tracking-widest"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </Field>
  );
}

function Enrol({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [enrolment, setEnrolment] = useState<MfaEnrolment | null>(null);
  const [code, setCode] = useState('');
  const [failure, setFailure] = useState<string | null>(null);

  const begin = useMutation({
    mutationFn: () => api.post<MfaEnrolment>('/api/v1/auth/mfa/enrolment'),
    onSuccess: (result) => {
      setFailure(null);
      setEnrolment(result);
    },
    onError: (error) => setFailure(accountErrorMessage(error, t)),
  });
  const confirm = useMutation({
    mutationFn: () => api.post('/api/v1/auth/mfa/confirm', { code: cleanCode(code) }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['my-mfa'] });
      onDone();
    },
    onError: (error) => setFailure(accountErrorMessage(error, t)),
  });

  if (!enrolment) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" loading={begin.isPending} onClick={() => begin.mutate()}>
          <ShieldCheck className="size-3.5" aria-hidden />
          {t('account.mfa_turn_on')}
        </Button>
        <Note failure={failure} done={null} />
      </div>
    );
  }

  return (
    <ol className="space-y-5 text-sm text-ink-700">
      <li className="space-y-2">
        <p className="font-medium text-ink-900">1. {t('account.mfa_step_app')}</p>
        <p className="text-xs text-ink-600">{t('account.mfa_step_app_hint')}</p>
      </li>
      <li className="space-y-2">
        <p className="font-medium text-ink-900">2. {t('account.mfa_step_add')}</p>
        <a
          href={enrolment.otpauth_uri}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-brand-50 px-3 text-xs font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-100 lg:hidden"
        >
          <Smartphone className="size-3.5" aria-hidden />
          {t('account.mfa_open_app')}
        </a>
        <p className="text-xs text-ink-600">{t('account.mfa_type_key')}</p>
        <p
          dir="ltr"
          className="select-all rounded-lg bg-ink-50 px-3 py-2 font-mono text-sm tracking-wider break-all text-ink-900 ring-1 ring-ink-200"
        >
          {groupSecret(enrolment.secret)}
        </p>
      </li>
      <li className="space-y-2">
        <p className="font-medium text-ink-900">3. {t('account.mfa_step_codes')}</p>
        <p className="text-xs text-ink-600">{t('account.mfa_step_codes_hint')}</p>
        <ul
          dir="ltr"
          className="grid grid-cols-2 gap-1.5 rounded-lg bg-ink-50 p-3 font-mono text-xs text-ink-900 ring-1 ring-ink-200 sm:grid-cols-5"
        >
          {enrolment.recovery_codes.map((recovery) => (
            <li key={recovery} className="select-all">
              {recovery}
            </li>
          ))}
        </ul>
      </li>
      <li className="space-y-2">
        <p className="font-medium text-ink-900">4. {t('account.mfa_step_confirm')}</p>
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (cleanCode(code)) confirm.mutate();
          }}
        >
          <CodeInput value={code} onChange={setCode} label={t('account.mfa_code')} />
          <Button type="submit" size="sm" loading={confirm.isPending} disabled={!cleanCode(code)}>
            {t('account.mfa_confirm')}
          </Button>
          <Note failure={failure} done={null} />
        </form>
      </li>
    </ol>
  );
}

function TurnOff() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState('');
  const [failure, setFailure] = useState<string | null>(null);
  const off = useMutation({
    mutationFn: () => api.post('/api/v1/auth/mfa/disable', { code: cleanCode(code) }),
    onSuccess: async () => {
      setOpen(false);
      setCode('');
      await queryClient.invalidateQueries({ queryKey: ['my-mfa'] });
    },
    onError: (error) => setFailure(accountErrorMessage(error, t)),
  });

  if (!open) {
    return (
      <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
        {t('account.mfa_turn_off')}
      </Button>
    );
  }
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (cleanCode(code)) off.mutate();
      }}
    >
      <CodeInput value={code} onChange={setCode} label={t('account.mfa_code_or_recovery')} />
      <Button
        type="submit"
        size="sm"
        variant="danger"
        loading={off.isPending}
        disabled={!cleanCode(code)}
      >
        {t('account.mfa_turn_off')}
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>
        {t('common.cancel')}
      </Button>
      <Note failure={failure} done={null} />
    </form>
  );
}

function TwoStep() {
  const { t } = useTranslation();
  const [justEnabled, setJustEnabled] = useState(false);
  const status = useQuery({
    queryKey: ['my-mfa'],
    queryFn: () => api.getAt<MfaStatus>('/api/v1/auth/mfa'),
  });

  return (
    <Card>
      <CardHeader title={t('account.mfa_title')} hint={t('account.mfa_hint')} />
      <div className="space-y-4 p-4">
        {status.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : status.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={accountErrorMessage(status.error, t)}
            onRetry={() => void status.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : (
          <>
            <p className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium text-ink-900">{t('account.mfa_state')}</span>
              {status.data.enabled ? (
                <Badge tone="success">{t('account.mfa_on')}</Badge>
              ) : (
                <Badge tone={status.data.required ? 'warn' : 'neutral'}>
                  {t('account.mfa_off')}
                </Badge>
              )}
            </p>
            {status.data.required ? (
              <p className="text-xs text-ink-600">{t('account.mfa_required_note')}</p>
            ) : null}
            {!status.data.available ? (
              <p className="rounded-lg bg-warn-100 px-3 py-2 text-xs text-warn-700">
                {t('account.mfa_unavailable')}
              </p>
            ) : status.data.enabled ? (
              <>
                {justEnabled ? (
                  <p role="status" className="text-xs text-accent-700">
                    {t('account.mfa_enabled_now')}
                  </p>
                ) : null}
                <p className="text-xs text-ink-600">
                  {t('account.mfa_codes_left', { count: status.data.recovery_codes_left })}
                </p>
                {status.data.required ? null : <TurnOff />}
              </>
            ) : (
              <Enrol onDone={() => setJustEnabled(true)} />
            )}
          </>
        )}
      </div>
    </Card>
  );
}

/** The signed-in person's own account, whatever their roles. */
export function AccountPage() {
  return (
    <div className="space-y-4">
      <Details />
      <PasswordForm />
      <TwoStep />
    </div>
  );
}
