import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, Loader2 } from 'lucide-react';

import { ApiError } from '../../lib/api/client';
import { useAuth } from './AuthProvider';
import { signInErrorMessage } from './errors';
import { LoginShell } from './LoginShell';
import { landingFor } from './session';

/** The depot's own staff: warehouse, quality, order desk, accounts, owner. */
export function LoginPage() {
  const { t } = useTranslation();
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Set once the server has accepted the password and asked for the code
  // from the authenticator app: the same form, one more box.
  const [askCode, setAskCode] = useState(false);
  const [code, setCode] = useState('');

  // Where they were headed before the door stopped them.
  const intended = (location.state as { from?: string } | null)?.from;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);

    try {
      const session = await signIn(
        email.trim(),
        password,
        askCode ? code.replace(/\s+/g, '') : undefined,
      );
      const destination = intended ?? landingFor(session);
      if (!destination) {
        // Credentials were right; the account simply opens nothing. Saying so
        // is better than dropping them into an empty shell.
        setError(t('auth.no_screens'));
        setBusy(false);
        return;
      }
      void navigate(destination, { replace: true });
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === 'mfa_required') {
        setAskCode(true);
        setError(null);
        setBusy(false);
        return;
      }
      setError(signInErrorMessage(caught, t));
      setBusy(false);
    }
  }

  return (
    <LoginShell>
      <h1 className="text-xl font-semibold tracking-tight text-ink-900">{t('auth.heading')}</h1>
      <p className="mt-1 text-sm text-ink-500">{t('auth.subheading')}</p>

      <form onSubmit={submit} className="mt-7 space-y-4" noValidate>
        <div>
          <label htmlFor="email" className="block text-[0.8125rem] font-medium text-ink-700">
            {t('auth.email')}
          </label>
          <input
            id="email"
            type="email"
            name="email"
            autoComplete="username"
            required
            dir="ltr"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 placeholder:text-ink-400 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
            placeholder="karim@atpharm.dz"
          />
        </div>

        <div>
          <label htmlFor="password" className="block text-[0.8125rem] font-medium text-ink-700">
            {t('auth.password')}
          </label>
          <input
            id="password"
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
          />
        </div>

        {askCode ? (
          <div>
            <label htmlFor="mfa-code" className="block text-[0.8125rem] font-medium text-ink-700">
              {t('auth.mfa_code')}
            </label>
            <p className="mt-0.5 text-xs text-ink-500">{t('auth.mfa_prompt')}</p>
            <input
              id="mfa-code"
              name="mfa-code"
              dir="ltr"
              autoFocus
              autoComplete="one-time-code"
              inputMode="text"
              maxLength={32}
              value={code}
              onChange={(event) => setCode(event.target.value)}
              className="mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 font-mono text-sm tracking-widest text-ink-900 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600"
            />
          </div>
        ) : null}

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
          disabled={busy || !email.trim() || !password || (askCode && !code.trim())}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-brand-600 text-sm font-medium text-white hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:bg-ink-300"
        >
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
          {busy ? t('auth.signing_in') : t('auth.sign_in')}
        </button>
      </form>

      <p className="mt-8 border-t border-ink-200 pt-5 text-[0.8125rem] text-ink-500">
        {t('auth.portal_prompt')}{' '}
        <Link
          to="/portal/login"
          className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600"
        >
          {t('auth.portal_link')}
        </Link>
      </p>
    </LoginShell>
  );
}
