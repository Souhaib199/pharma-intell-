import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, Loader2 } from 'lucide-react';

import { signInErrorMessage } from '../auth/errors';
import { LoginShell } from '../auth/LoginShell';
import { usePortalAuth } from './PortalAuthProvider';

/** The pharmacy's door. A different realm, not a role inside the depot's. */
export function PortalLoginPage() {
  const { t } = useTranslation();
  const { signIn } = usePortalAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);

    try {
      await signIn(email.trim(), password);
      void navigate('/portal', { replace: true });
    } catch (caught) {
      setError(signInErrorMessage(caught, t));
      setBusy(false);
    }
  }

  return (
    <LoginShell>
      <h1 className="text-xl font-semibold tracking-tight text-ink-900">
        {t('auth.portal_heading')}
      </h1>
      <p className="mt-1 text-sm text-ink-500">{t('auth.portal_subheading')}</p>

      <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
        <div>
          <label htmlFor="portal-email" className="block text-[0.8125rem] font-medium text-ink-700">
            {t('auth.email')}
          </label>
          <input
            id="portal-email"
            type="email"
            name="email"
            autoComplete="username"
            required
            dir="ltr"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 placeholder:text-ink-400 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
            placeholder="pharmacie@exemple.dz"
          />
        </div>

        <div>
          <label
            htmlFor="portal-password"
            className="block text-[0.8125rem] font-medium text-ink-700"
          >
            {t('auth.password')}
          </label>
          <input
            id="portal-password"
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
          />
        </div>

        <p className="-mt-2 text-end text-[0.8125rem]">
          <Link
            to="/portal/reset"
            className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600"
          >
            {t('portal_access.forgot_link')}
          </Link>
        </p>

        {error ? (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-[0.8125rem] text-danger-700"
          >
            <AlertCircle className="mt-px size-4 shrink-0" aria-hidden />
            <span dir="auto">{error}</span>
          </p>
        ) : null}

        <button
          type="submit"
          disabled={busy || !email.trim() || !password}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-brand-600 text-sm font-medium text-white hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:bg-ink-300"
        >
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
          {busy ? t('auth.signing_in') : t('auth.sign_in')}
        </button>
      </form>

      <p className="mt-4 text-center text-[0.8125rem]">
        <Link
          to="/portal/welcome"
          className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600"
        >
          {t('welcome.no_account')}
        </Link>
      </p>

      <p className="mt-8 border-t border-ink-200 pt-5 text-[0.8125rem] text-ink-500">
        {t('auth.staff_prompt')}{' '}
        <Link
          to="/login"
          className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600"
        >
          {t('auth.staff_link')}
        </Link>
      </p>
    </LoginShell>
  );
}
