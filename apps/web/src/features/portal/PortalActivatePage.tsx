import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Loader2 } from 'lucide-react';

import { api } from '../../lib/api/client';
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
import { usePortalAuth } from './PortalAuthProvider';

type Preview = {
  status:
    | 'valid'
    | 'invalid'
    | 'accepted'
    | 'revoked'
    | 'expired'
    | 'pharmacy_inactive'
    | 'pharmacy_suspended';
  email: string | null;
  pharmacy_name: string | null;
};

/**
 * Where the depot's invitation link lands.
 *
 * The pharmacist has a token and nothing else. The page first asks the
 * server what the token is worth, so a used or expired link says so in
 * words instead of failing at the last button, then takes a password and
 * signs the pharmacy straight in.
 */
export function PortalActivatePage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const { activate } = usePortalAuth();
  const navigate = useNavigate();
  const fields = useNewPassword();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const preview = useQuery({
    queryKey: ['portal', 'invitation', token],
    queryFn: () => api.getAt<Preview>(`/api/v1/portal/invitations/${encodeURIComponent(token)}`),
    enabled: token.length > 0,
    retry: false,
  });

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !fields.ready) return;
    setBusy(true);
    setError(null);
    try {
      await activate(token, fields.password);
      void navigate('/portal', { replace: true });
    } catch (caught) {
      setError(signInErrorMessage(caught, t));
      setBusy(false);
    }
  }

  const status: Preview['status'] | null = !token ? 'invalid' : (preview.data?.status ?? null);

  return (
    <LoginShell>
      <h1 className="text-xl font-semibold tracking-tight text-ink-900">
        {t('portal_access.activate_heading')}
      </h1>

      {status === null ? (
        preview.isError ? (
          <Notice>{t('auth.unreachable')}</Notice>
        ) : (
          <Loader2 className="mt-6 size-5 animate-spin text-ink-400" aria-hidden />
        )
      ) : status === 'valid' ? (
        <>
          <p className="mt-1 text-sm text-ink-500">
            {t('portal_access.activate_for')}{' '}
            <bdi className="font-medium text-ink-700">{preview.data?.pharmacy_name}</bdi>
          </p>
          <p className="mt-1 text-sm text-ink-500" dir="ltr">
            {preview.data?.email}
          </p>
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
              {t('portal_access.activate_submit')}
            </SubmitButton>
          </form>
        </>
      ) : (
        <>
          <Notice>{t(`portal_access.invitation_${status}`)}</Notice>
          <BackToSignIn />
        </>
      )}
    </LoginShell>
  );
}
