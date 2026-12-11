import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';

import { ApiError, api, onSessionLost, setCsrfToken } from '../../lib/api/client';
import { toSession, type Session } from './session';

/**
 * Who is signed in, for the depot's own staff.
 *
 * The session itself lives in an http-only cookie the browser will not show us,
 * so there is nothing to read on start-up and nothing to keep in local storage.
 * The only way to learn whether a session exists is to ask the server, which is
 * what `loading` is: the one moment where neither the application nor the login
 * screen is the right thing to show.
 */

export type AuthState =
  { status: 'loading' } | { status: 'anonymous' } | { status: 'authenticated'; session: Session };

type AuthContextValue = {
  state: AuthState;
  /** Resolves on success; throws ApiError so the form can show the reason. */
  /** `mfaCode` is sent only on the second try, once the server asked for it. */
  signIn: (email: string, password: string, mfaCode?: string) => Promise<Session>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading' });

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const me = await api.get('/api/v1/auth/me');
        if (cancelled) return;
        setCsrfToken('staff', me.csrf_token);
        setState({ status: 'authenticated', session: toSession(me) });
      } catch (error) {
        if (cancelled) return;
        // 401 is the ordinary answer for a visitor with no session. Anything
        // else — the server being unreachable, say — still leaves us unable to
        // prove a session, so the login screen is the honest thing to show.
        if (!(error instanceof ApiError)) throw error;
        setState({ status: 'anonymous' });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  // A session that expires mid-screen drops the user back to the door rather
  // than leaving a page of failed requests behind.
  useEffect(
    () =>
      onSessionLost(() => {
        setCsrfToken('staff', null);
        setState((current) => (current.status === 'loading' ? current : { status: 'anonymous' }));
      }),
    [],
  );

  const signIn = useCallback(async (email: string, password: string, mfaCode?: string) => {
    const user = await api.post<Parameters<typeof toSession>[0]>('/api/v1/auth/login', {
      email,
      password,
      ...(mfaCode ? { mfa_code: mfaCode } : {}),
    });
    setCsrfToken('staff', user.csrf_token);
    const session = toSession(user);
    setState({ status: 'authenticated', session });
    return session;
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.post('/api/v1/auth/logout');
    } catch {
      // The cookie may already be gone, or the network may be down. Either
      // way the local session ends: refusing to sign out because the server
      // could not be reached would strand the user on a dead screen.
    }
    setCsrfToken('staff', null);
    setState({ status: 'anonymous' });
  }, []);

  const value = useMemo(() => ({ state, signIn, signOut }), [state, signIn, signOut]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside an AuthProvider');
  return value;
}

/** The signed-in person, or null. For screens that render either way. */
export function useSession(): Session | null {
  const { state } = useAuth();
  return state.status === 'authenticated' ? state.session : null;
}
