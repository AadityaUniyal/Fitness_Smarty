import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, ApiError, clearCache, messageOf, renewSessionIfOld, setUnauthorizedHandler, tokenStore } from './api';
import { outbox } from './outbox';
import { setsQueue } from './setsQueue';
import { clearRecents } from './recents';
import type { User } from './types';

type Status = 'loading' | 'signedOut' | 'signedIn' | 'unreachable';

interface AuthValue {
  status: Status;
  user: User | null;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  /** Sign in or sign up with a Google ID token. */
  googleSignIn: (credential: string) => Promise<void>;
  /** Set a new password from an emailed reset link, then sign in. */
  resetPassword: (token: string, newPassword: string) => Promise<void>;
  startDemo: () => Promise<void>;
  /** Ends the session on the server too. Never waits for it: offline, this device is signed out at once and the
   * server stops accepting the token when it expires. */
  signOut: () => void;
  setUser: (user: User) => void;
  retry: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<Status>(tokenStore.get() ? 'loading' : 'signedOut');
  const [error, setError] = useState<string | null>(null);

  /** Forget the session on this device only: for a token the server has already refused. */
  const clearSession = useCallback(() => {
    tokenStore.clear();
    clearCache();
    clearRecents();
    setUser(null);
    setStatus('signedOut');
  }, []);

  const signOut = useCallback(() => {
    // The request reads the token before it is cleared below; its outcome doesn't matter here.
    if (tokenStore.get()) api.logout().catch(() => undefined);
    clearSession();
  }, [clearSession]);

  const loadUser = useCallback(async () => {
    setStatus('loading');
    try {
      setUser(await api.me());
      setStatus('signedIn');
      void renewSessionIfOld();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        clearSession();
      } else {
        setError(messageOf(e));
        setStatus('unreachable');
      }
    }
  }, [clearSession]);

  // Queued meals are only sent with the token of the person who logged them.
  useEffect(() => {
    const id = status === 'signedIn' && user ? user.id : null;
    outbox.setUser(id);
    setsQueue.setUser(id);
  }, [status, user?.id]);

  useEffect(() => {
    setUnauthorizedHandler(clearSession);
    if (tokenStore.get()) void loadUser();
    return () => setUnauthorizedHandler(null);
  }, [clearSession, loadUser]);

  // An installed app can stay open for days: renew when it comes back to the screen, not only at start-up.
  useEffect(() => {
    if (status !== 'signedIn') return;
    const onVisible = () => {
      if (document.visibilityState === 'visible') void renewSessionIfOld();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [status]);

  const startSession = useCallback(async (token: string) => {
    tokenStore.set(token);
    try {
      setUser(await api.me());
      setStatus('signedIn');
    } catch (e) {
      // Never leave a half-started session behind: the next reload would sign in silently.
      tokenStore.clear();
      throw e;
    }
  }, []);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      error,
      login: async (email, password) => startSession((await api.login({ email, password })).access_token),
      register: async (name, email, password) =>
        startSession((await api.register({ name, email, password })).access_token),
      resetPassword: async (token, newPassword) =>
        startSession((await api.resetPassword(token, newPassword)).access_token),
      googleSignIn: async (credential) => startSession((await api.google(credential)).access_token),
      startDemo: async () => startSession((await api.demo()).access_token),
      signOut,
      setUser,
      retry: () => void loadUser(),
    }),
    [status, user, error, startSession, signOut, loadUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>');
  return value;
}

/** For pages behind the signed-in gate, where a user is guaranteed. */
export function useUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error('useUser called while signed out');
  return user;
}
