import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';

import { ApiError, api } from '../../lib/api/client';
import { signInErrorMessage } from '../auth/errors';
import { LoginShell } from '../auth/LoginShell';
import {
  BackToSignIn,
  Field,
  FormError,
  Notice,
  SubmitButton,
  useNewPassword,
} from './PortalAccessForms';

/**
 * Both halves of a forgotten password, on one address.
 *
 * Without a token it asks for the email and always answers the same way,
 * because saying "no such account" would tell a stranger which pharmacies
 * have one. With the token from the email it takes the new password.
 */
export function PortalResetPage() {
  const [params] = useSearchParams();
  const token = params.get('token');
  return <LoginShell>{token ? <ChooseNew token={token} /> : <AskForLink />}</LoginShell>;
}

function AskForLink() {
  const { t } = useTranslation();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.post('/api/v1/portal/password/reset/request', { email: email.trim() });
      setSent(true);
    } catch (caught) {
      setError(signInErrorMessage(caught, t));
    }
    setBusy(false);
  }

  return (
    <>
      <h1 className="text-xl font-semibold tracking-tight text-ink-900">
        {t('portal_access.forgot_heading')}
      </h1>
      {sent ? (
        <Notice>{t('portal_access.forgot_sent')}</Notice>
      ) : (
        <>
          <p className="mt-1 text-sm text-ink-500">{t('portal_access.forgot_lead')}</p>
          <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
            <Field
              id="portal-reset-email"
              type="email"
              label={t('auth.email')}
              value={email}
              onChange={setEmail}
              autoComplete="username"
            />
            <FormError message={error} />
            <SubmitButton busy={busy} disabled={!email.trim()}>
              {t('portal_access.forgot_submit')}
            </SubmitButton>
          </form>
        </>
      )}
      <BackToSignIn />
    </>
  );
}

function ChooseNew({ token }: { token: string }) {
  const { t } = useTranslation();
  const fields = useNewPassword();
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !fields.ready) return;
    setBusy(true);
    setError(null);
    try {
      await api.post('/api/v1/portal/password/reset/confirm', {
        token,
        new_password: fields.password,
        confirm_password: fields.confirm,
      });
      setDone(true);
    } catch (caught) {
      setError(
        caught instanceof ApiError && caught.code === 'not_found'
          ? t('portal_access.reset_link_dead')
          : signInErrorMessage(caught, t),
      );
    }
    setBusy(false);
  }

  return (
    <>
      <h1 className="text-xl font-semibold tracking-tight text-ink-900">
        {t('portal_access.reset_heading')}
      </h1>
      {done ? (
        <Notice>{t('portal_access.reset_done')}</Notice>
      ) : (
        <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
          <Field
            id="portal-new-password"
            type="password"
            label={t('portal_access.new_password')}
            value={fields.password}
            onChange={fields.setPassword}
            autoComplete="new-password"
          />
          <Field
            id="portal-confirm-password"
            type="password"
            label={t('portal_access.confirm_password')}
            value={fields.confirm}
            onChange={fields.setConfirm}
            autoComplete="new-password"
          />
          <FormError message={fields.mismatch ? t('portal_access.mismatch') : error} />
          <SubmitButton busy={busy} disabled={!fields.ready}>
            {t('portal_access.reset_submit')}
          </SubmitButton>
        </form>
      )}
      <BackToSignIn />
    </>
  );
}
