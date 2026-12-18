import { useState, type FormEvent } from 'react';
import { ReauthNotice } from '@/components/ReauthNotice';
import { Button, Card, Field, InlineError, Input } from '@/components/ui';
import { api, messageOf, needsRecentSignIn, tokenStore } from '@/lib/api';

/**
 * Change the password and sign out other devices. Both calls end every older session on the server and return
 * a fresh token for this device, which is stored so this tab stays signed in.
 *
 * Signing out everywhere, and setting a first password on a Google-only account, need a sign-in from the last few
 * minutes (so a copied token can't do either); when the server says so, the card offers to sign in again.
 */
export function SessionsCard({ isDemo, hasPassword = true }: { isDemo: boolean; hasPassword?: boolean }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState<'password' | 'revoke' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reauth, setReauth] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  function fail(err: unknown) {
    if (needsRecentSignIn(err)) setReauth(messageOf(err));
    else setError(messageOf(err));
  }

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setReauth(null);
    setDone(null);
    if (next.length < 8) return setError('Use at least 8 characters for your new password.');
    if (next !== confirm) return setError('The two new passwords don’t match.');
    if (hasPassword && next === current) return setError('Choose a password that is different from the current one.');
    setBusy('password');
    try {
      const { access_token } = await api.changePassword({
        current_password: hasPassword ? current : '',
        new_password: next,
      });
      tokenStore.set(access_token);
      setCurrent('');
      setNext('');
      setConfirm('');
      setDone(
        hasPassword
          ? 'Password changed. Other devices have been signed out.'
          : 'Password set. You can now sign in with your email too. Other devices have been signed out.',
      );
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  }

  async function signOutEverywhere() {
    setError(null);
    setReauth(null);
    setDone(null);
    setBusy('revoke');
    try {
      const { access_token } = await api.signOutEverywhere();
      tokenStore.set(access_token);
      setDone('Signed out on every other device. You stay signed in here.');
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  }

  if (isDemo) return null;

  return (
    <Card title="Password and sessions">
      <form onSubmit={changePassword} className="space-y-3" noValidate>
        {!hasPassword && (
          <p className="text-sm text-muted">
            You sign in with Google. Set a password if you also want to sign in with your email.
          </p>
        )}
        {hasPassword && (
          <Field label="Current password" htmlFor="current-password">
            <Input
              id="current-password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          </Field>
        )}
        <Field label="New password" htmlFor="new-password" hint="At least 8 characters.">
          <Input
            id="new-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={next}
            onChange={(e) => setNext(e.target.value)}
          />
        </Field>
        <Field label="New password again" htmlFor="confirm-password">
          <Input
            id="confirm-password"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </Field>
        <Button
          type="submit"
          variant="secondary"
          loading={busy === 'password'}
          disabled={(hasPassword && !current) || !next || !confirm}
        >
          {hasPassword ? 'Change password' : 'Set a password'}
        </Button>
      </form>
      <div className="mt-5 border-t-2 border-dashed border-line/20 pt-4">
        <p className="text-sm text-muted">
          Lost a phone, or signed in on a shared computer? This signs out every device except this one.
        </p>
        <Button variant="secondary" size="sm" className="mt-3" loading={busy === 'revoke'} onClick={signOutEverywhere}>
          Sign out everywhere else
        </Button>
      </div>
      <div className="mt-3" aria-live="polite">
        {done && (
          <p className="mb-2 rounded-xl border border-line bg-lime-soft px-3 py-2 text-sm font-semibold">{done}</p>
        )}
        {reauth && <ReauthNotice message={reauth} />}
        <InlineError message={error} />
      </div>
    </Card>
  );
}
