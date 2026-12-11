import { useState } from 'react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { AlertCircle, Loader2 } from 'lucide-react';

/**
 * The pieces the activation and reset screens share with the sign-in form,
 * so the three doors a pharmacist meets look like one door.
 */

const INPUT =
  'mt-1.5 block w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 placeholder:text-ink-400 focus:border-brand-600 focus:outline-2 focus:outline-offset-1 focus:outline-brand-600';

const LINK =
  'font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:decoration-brand-600';

export function Field({
  id,
  label,
  type,
  value,
  onChange,
  autoComplete,
}: {
  id: string;
  label: string;
  type: 'email' | 'password';
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-[0.8125rem] font-medium text-ink-700">
        {label}
      </label>
      <input
        id={id}
        type={type}
        name={id}
        autoComplete={autoComplete}
        required
        dir={type === 'email' ? 'ltr' : undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={INPUT}
      />
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-lg bg-danger-100 px-3 py-2 text-[0.8125rem] text-danger-700"
    >
      <AlertCircle className="mt-px size-4 shrink-0" aria-hidden />
      <span dir="auto">{message}</span>
    </p>
  );
}

export function SubmitButton({
  busy,
  disabled,
  children,
}: {
  busy: boolean;
  disabled: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="submit"
      disabled={busy || disabled}
      className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-brand-600 text-sm font-medium text-white hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:bg-ink-300"
    >
      {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
      {children}
    </button>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="mt-6 rounded-lg bg-ink-100 px-3 py-2.5 text-[0.8125rem] text-ink-700" dir="auto">
      {children}
    </p>
  );
}

export function BackToSignIn() {
  const { t } = useTranslation();
  return (
    <p className="mt-6 text-center text-[0.8125rem]">
      <Link to="/portal/login" className={LINK}>
        {t('portal_access.back_to_sign_in')}
      </Link>
    </p>
  );
}

/** Two password boxes that must agree before anything is sent. */
export function useNewPassword() {
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  return {
    password,
    confirm,
    setPassword,
    setConfirm,
    ready: password.length > 0 && password === confirm,
    mismatch: confirm.length > 0 && password !== confirm,
  };
}

export { LINK };
