import { useTranslation } from 'react-i18next';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { Loader2, Lock } from 'lucide-react';

import { useAuth } from './AuthProvider';
import { can } from './session';

/** While the server is being asked whether a session exists, show neither. */
function Waiting() {
  const { t } = useTranslation();
  return (
    <div className="grid min-h-screen place-items-center bg-board">
      <p className="flex items-center gap-2 text-sm text-ink-500">
        <Loader2 className="size-4 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    </div>
  );
}

/**
 * Signed in, but this screen is not theirs.
 *
 * Reached by typing a URL or following a stale link, since the rail only ever
 * offers screens the account holds. It names the screen rather than the
 * permission code: the person reading it cannot act on `quality.release`.
 */
function Withheld() {
  const { t } = useTranslation();
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <div className="max-w-sm text-center">
        <Lock className="mx-auto size-6 text-ink-400" aria-hidden />
        <h2 className="mt-3 text-base font-semibold text-ink-900">{t('auth.withheld_title')}</h2>
        <p className="mt-1.5 text-sm text-ink-500">{t('auth.withheld_body')}</p>
      </div>
    </div>
  );
}

/** Everything inside needs a session. Anonymous visitors go to the door. */
export function RequireAuth() {
  const { state } = useAuth();
  const location = useLocation();

  if (state.status === 'loading') return <Waiting />;
  if (state.status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

/** One screen, guarded by the single permission that reveals it. */
export function RequirePermission({ permission }: { permission: string }) {
  const { state } = useAuth();
  const session = state.status === 'authenticated' ? state.session : null;
  return can(session, permission) ? <Outlet /> : <Withheld />;
}
