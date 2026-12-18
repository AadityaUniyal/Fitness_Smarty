import { useLocation, useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui';
import { useAuth } from '@/lib/auth';

/** What the sign-in page receives in the router state: come back here once signed in again. */
interface ReauthState {
  returnTo: string;
  reauth: true;
}

/** The page to return to after signing in again, if the router state holds a safe one (an in-app path). */
export function returnPathFrom(state: unknown): string | null {
  const path = (state as Partial<ReauthState> | null)?.returnTo;
  return typeof path === 'string' && path.startsWith('/') && !path.startsWith('//') ? path : null;
}

export function isReauth(state: unknown): boolean {
  return (state as Partial<ReauthState> | null)?.reauth === true;
}

/**
 * Shown when the server refuses an action because the sign-in is too old (deleting the account, signing out
 * everywhere, setting a first password). Signing in again proves it is still the same person; the sign-in page
 * then brings them back to this page to try once more.
 */
export function ReauthNotice({ message }: { message: string }) {
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  function signInAgain() {
    // No question about unsent saves: the same person comes straight back, and the saves wait for them (they are
    // kept for their account and sent once they are signed in again).
    signOut();
    const state: ReauthState = { returnTo: pathname, reauth: true };
    navigate('/login', { state });
  }

  return (
    <div role="alert" className="rounded-xl border border-line bg-sun-soft px-3 py-2 text-sm">
      <p className="font-semibold">{message}</p>
      <p className="mt-1 text-muted">
        This needs a sign-in from the last few minutes. You’ll come back here afterwards.
      </p>
      <Button variant="secondary" size="sm" className="mt-2" onClick={signInAgain}>
        Sign in again
      </Button>
    </div>
  );
}
