import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';

import { ApiError, api, onSessionLost, setCsrfToken } from '../../lib/api/client';
import { toPortalSession, type PortalSession } from './portal-session';

export type PortalAuthState =
  | { status: 'loading' }
  | { status: 'anonymous' }
  | { status: 'authenticated'; session: PortalSession };

type PortalAuthContextValue = {
  state: PortalAuthState;
  signIn: (email: string, password: string) => Promise<PortalSession>;
  /** Turns an invitation into an account, and signs the pharmacy in with it. */
  activate: (token: string, password: string) => Promise<PortalSession>;
  signOut: () => Promise<void>;
};

const PortalAuthContext = createContext<PortalAuthContextValue | null>(null);

export function PortalAuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<PortalAuthState>({ status: 'loading' });

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const me = await api.get('/api/v1/portal/me');
        // Kept in memory and sent as X-CSRF-Token: a proxy may have dropped
        // the portal CSRF cookie, as it did the staff one.
        if (!cancelled) setCsrfToken('portal', me.csrf_token);
        if (!cancelled) setState({ status: 'authenticated', session: toPortalSession(me) });
      } catch (error) {
        if (cancelled) return;
        if (!(error instanceof ApiError)) throw error;
        setState({ status: 'anonymous' });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(
    () =>
      onSessionLost(() => {
        setCsrfToken('portal', null);
        setState((current) => (current.status === 'loading' ? current : { status: 'anonymous' }));
      }),
    [],
  );

  const signIn = useCallback(async (email: string, password: string) => {
    const me = await api.post<Parameters<typeof toPortalSession>[0]>('/api/v1/portal/login', {
      email,
      password,
    });
    setCsrfToken('portal', me.csrf_token);
    const session = toPortalSession(me);
    setState({ status: 'authenticated', session });
    return session;
  }, []);

  const activate = useCallback(async (token: string, password: string) => {
    const me = await api.post<Parameters<typeof toPortalSession>[0]>('/api/v1/portal/activate', {
      token,
      password,
    });
    setCsrfToken('portal', me.csrf_token);
    const session = toPortalSession(me);
    setState({ status: 'authenticated', session });
    return session;
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.post('/api/v1/portal/logout');
    } catch {
      // Ending the local session regardless: see AuthProvider.
    }
    setCsrfToken('portal', null);
    setState({ status: 'anonymous' });
  }, []);

  const value = useMemo(
    () => ({ state, signIn, activate, signOut }),
    [state, signIn, activate, signOut],
  );

  return <PortalAuthContext.Provider value={value}>{children}</PortalAuthContext.Provider>;
}

export function usePortalAuth(): PortalAuthContextValue {
  const value = useContext(PortalAuthContext);
  if (!value) throw new Error('usePortalAuth must be used inside a PortalAuthProvider');
  return value;
}

export function usePortalSession(): PortalSession | null {
  const { state } = usePortalAuth();
  return state.status === 'authenticated' ? state.session : null;
}
