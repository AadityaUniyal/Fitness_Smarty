import { useEffect, useRef, useState, type ReactNode } from 'react';
import { discardActivity, flushActivityOutbox, pendingActivity } from '@/lib/activityOutbox';
import { useAuth, useUser } from '@/lib/auth';
import { outbox } from '@/lib/outbox';
import { setsQueue } from '@/lib/setsQueue';
import { Button, Dialog, InlineError } from './ui';

/** Saves still waiting on this device for the signed-in account. Each queue lists only that account's own. */
export interface Unsent {
  meals: number;
  /** Workout sets, counted one by one (a queued save holds all the sets of one exercise). */
  sets: number;
  /** Activity days (steps, sleep, water) and cardio sessions. */
  activity: number;
}

const NOTHING: Unsent = { meals: 0, sets: 0, activity: 0 };
const total = ({ meals, sets, activity }: Unsent) => meals + sets + activity;

export async function countUnsent(userId: number): Promise<Unsent> {
  const [meals, saves] = await Promise.all([outbox.pending(), setsQueue.pending()]);
  return {
    meals: meals.length,
    // At least one per save, so a save that clears an exercise (no sets) is never missed.
    sets: saves.reduce((n, s) => n + Math.max(1, s.body.sets.length), 0),
    activity: pendingActivity(userId),
  };
}

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "2 meals, 3 workout sets and 1 activity entry", and whether that is a single thing ("it") or more ("them"). */
function describeUnsent(unsent: Unsent) {
  const { meals, sets, activity } = unsent;
  const parts = [
    meals > 0 && count(meals, 'meal', 'meals'),
    sets > 0 && count(sets, 'workout set', 'workout sets'),
    activity > 0 && count(activity, 'activity entry', 'activity entries'),
  ].filter((p): p is string => Boolean(p));
  const what = parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}` : parts.join('');
  return { what, one: total(unsent) === 1 };
}

/** Only the browser's own flag: a server that didn't answer a moment ago may answer now, so that is worth a try. */
function useBrowserOffline(): boolean {
  const [offline, setOffline] = useState(() => typeof navigator !== 'undefined' && navigator.onLine === false);
  useEffect(() => {
    const update = () => setOffline(navigator.onLine === false);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  return offline;
}

/**
 * Sign-out for the Sign out buttons. If this account still has meals or workout sets waiting on the device, it
 * asks first (send them now, or discard them), because on a shared phone they would otherwise stay behind under
 * this person's account. With nothing waiting it signs out at once, as before. The forced ways out never ask and
 * call useAuth().signOut directly: an expired session (the saves wait for the next sign-in), signing in again for
 * a sensitive action (the same person comes straight back), and account deletion (the saves are already gone).
 */
export function useSignOut(after?: () => void): { requestSignOut: () => void; signOutDialog: ReactNode } {
  const { signOut } = useAuth();
  const userId = useUser().id;
  const [unsent, setUnsent] = useState<Unsent | null>(null);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState<'send' | 'discard' | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const offline = useBrowserOffline();
  // Bumped when the dialog closes or the screen goes away, so work still running then (a slow send, say) can't
  // sign the person out after they pressed Cancel, or after a refused token has already signed them out.
  const round = useRef(0);
  useEffect(
    () => () => {
      round.current += 1;
    },
    [],
  );

  function finish() {
    setUnsent(null);
    signOut();
    after?.();
  }

  function requestSignOut() {
    const at = round.current;
    void countUnsent(userId)
      .catch(() => NOTHING) // the queues can't be read (storage blocked): sign out as before
      .then((n) => {
        if (round.current !== at) return;
        if (total(n) === 0) return finish();
        setTried(false);
        setProblem(null);
        setUnsent(n);
      });
  }

  function cancel() {
    round.current += 1;
    setUnsent(null);
    setBusy(null);
  }

  async function sendNow() {
    const at = round.current;
    setBusy('send');
    setProblem(null);
    // Each queue keeps whatever couldn't go; retryNow skips the wait between automatic retries.
    await Promise.allSettled([outbox.retryNow(), setsQueue.flush(), flushActivityOutbox(userId)]);
    const left = await countUnsent(userId).catch(() => unsent);
    if (round.current !== at) return;
    setBusy(null);
    if (left && total(left) === 0) return finish();
    if (left) setUnsent(left);
    setTried(true);
  }

  async function discard() {
    const at = round.current;
    setBusy('discard');
    setProblem(null);
    try {
      await Promise.all([outbox.discardAll(), setsQueue.discardAll()]);
      discardActivity(userId);
    } catch {
      if (round.current !== at) return;
      setBusy(null);
      setProblem('Couldn’t clear them from this device. Try again.');
      return;
    }
    if (round.current === at) finish();
  }

  const signOutDialog = unsent && (
    <UnsentDialog
      unsent={unsent}
      tried={tried}
      busy={busy}
      offline={offline}
      problem={problem}
      onSend={sendNow}
      onDiscard={discard}
      // Removing saves is quick and can't be half undone, so it isn't interrupted.
      onCancel={busy === 'discard' ? () => undefined : cancel}
    />
  );
  return { requestSignOut, signOutDialog };
}

function UnsentDialog({
  unsent,
  tried,
  busy,
  offline,
  problem,
  onSend,
  onDiscard,
  onCancel,
}: {
  unsent: Unsent;
  tried: boolean;
  busy: 'send' | 'discard' | null;
  offline: boolean;
  problem: string | null;
  onSend: () => void;
  onDiscard: () => void;
  onCancel: () => void;
}) {
  const { what, one } = describeUnsent(unsent);
  const status = tried
    ? `Couldn’t send everything. ${what} ${one ? 'is' : 'are'} still waiting.`
    : `${what} ${one ? 'hasn’t' : 'haven’t'} reached the server yet.`;
  return (
    <Dialog
      alert
      title="Before you sign out"
      onClose={onCancel}
      description={
        <>
          <p aria-live="polite">
            {status} If you discard {one ? 'it, it’s' : 'them, they’re'} gone for good.
          </p>
          {offline && <p className="mt-2 text-muted">You’re offline, so {one ? 'it' : 'they'} can’t be sent now.</p>}
        </>
      }
    >
      {problem && (
        <div className="mt-3">
          <InlineError message={problem} />
        </div>
      )}
      <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        <Button loading={busy === 'send'} disabled={offline || busy === 'discard'} onClick={onSend}>
          Send now
        </Button>
        <Button variant="danger" loading={busy === 'discard'} disabled={busy === 'send'} onClick={onDiscard}>
          Discard and sign out
        </Button>
        <Button variant="ghost" data-autofocus disabled={busy === 'discard'} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </Dialog>
  );
}
