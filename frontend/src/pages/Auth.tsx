import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { GoogleButton } from '@/components/GoogleButton';
import { isReauth, returnPathFrom } from '@/components/ReauthNotice';
import { Logo } from '@/components/Layout';
import { Button, Field, InlineError, Input } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { useAuth } from '@/lib/auth';

export function AuthShell({ title, children, footer }: { title: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="auth-glow min-h-dvh">
      <div className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-4 py-12">
        <Link to="/" viewTransition className="mb-10 self-start">
          <Logo />
        </Link>
        <div className="relative rounded-3xl border border-line bg-surface/80 p-7 shadow-lift backdrop-blur">
          <h1 className="font-display text-5xl">{title}</h1>
          <div className="mt-6">{children}</div>
        </div>
        <p className="mt-6 text-[15px]">{footer}</p>
      </div>
    </div>
  );
}

const linkClass =
  'font-bold text-lime underline decoration-lime/40 decoration-2 underline-offset-4 hover:decoration-lime';

type AuthFeatures = Awaited<ReturnType<typeof api.authFeatures>>;

/** What the server offers (password reset, Google sign-in). Null until it answers; an old or sleeping server
 * just means neither is offered. */
function useAuthFeatures(): AuthFeatures | null {
  const [features, setFeatures] = useState<AuthFeatures | null>(null);
  useEffect(() => {
    let current = true;
    api.authFeatures().then(
      (f) => current && setFeatures(f),
      () => undefined,
    );
    return () => {
      current = false;
    };
  }, []);
  return features;
}

/** "Sign in with Google" above the email form, when the server has a Google client id. New accounts go on to
 * onboarding; the app's own routing sends anyone not yet onboarded there. */
function GoogleSection({
  clientId,
  context,
  returnTo = '/',
}: {
  clientId?: string | null;
  context: 'signin' | 'signup';
  returnTo?: string;
}) {
  const { googleSignIn } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  if (!clientId) return null;
  return (
    <div className="mb-2">
      <GoogleButton
        clientId={clientId}
        context={context}
        onCredential={async (credential) => {
          setError(null);
          try {
            await googleSignIn(credential);
            navigate(returnTo);
          } catch (err) {
            setError(messageOf(err));
          }
        }}
      />
      <InlineError message={error} />
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  // Sent here to sign in again before a sensitive action on Me (components/ReauthNotice.tsx): go back there after.
  const { state } = useLocation();
  const returnTo = returnPathFrom(state) ?? '/';
  const reauth = isReauth(state);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const features = useAuthFeatures();
  const canReset = features?.password_reset ?? false;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate(returnTo);
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Welcome back"
      footer={
        <>
          New here?{' '}
          <Link to="/register" viewTransition className={linkClass}>
            Create an account
          </Link>
        </>
      }
    >
      {reauth && (
        <p role="status" className="mb-4 rounded-xl border border-line bg-sun-soft px-3 py-2 text-sm font-semibold">
          For your safety, sign in again to finish what you started. You’ll go straight back.
        </p>
      )}
      <GoogleSection clientId={features?.google_client_id} context="signin" returnTo={returnTo} />
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email" htmlFor="email">
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password" htmlFor="password">
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <InlineError message={error} />
        <Button type="submit" loading={busy} size="lg" className="w-full">
          Sign in
        </Button>
        {canReset && (
          <p className="text-center text-sm">
            <Link to="/forgot-password" viewTransition className={linkClass}>
              Forgot your password?
            </Link>
          </p>
        )}
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const features = useAuthFeatures();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password.length < 8) {
      setError('Use at least 8 characters for your password.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await register(name.trim(), email.trim(), password);
      navigate('/onboarding');
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Make your account"
      footer={
        <>
          Already have one?{' '}
          <Link to="/login" viewTransition className={linkClass}>
            Sign in
          </Link>
        </>
      }
    >
      <GoogleSection clientId={features?.google_client_id} context="signup" />
      <form onSubmit={submit} className="space-y-4">
        <Field label="Your name" htmlFor="name">
          <Input
            id="name"
            autoComplete="given-name"
            required
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="Email" htmlFor="email">
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password" htmlFor="password" hint="At least 8 characters.">
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <InlineError message={error} />
        <Button type="submit" loading={busy} size="lg" className="w-full">
          Create account
        </Button>
        <p className="text-center text-sm text-muted">
          See{' '}
          <Link to="/privacy" className={linkClass}>
            what Smarty stores
          </Link>{' '}
          and how to delete it.
        </p>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setSent((await api.forgotPassword(email.trim())).detail);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Forgot it?"
      footer={
        <>
          Remembered it?{' '}
          <Link to="/login" viewTransition className={linkClass}>
            Sign in
          </Link>
        </>
      }
    >
      {sent ? (
        <p role="status" className="text-[15px]">
          {sent} Check your spam folder too.
        </p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <p className="text-[15px] text-muted">
            Enter your account's email and we'll send a link to set a new password.
          </p>
          <Field label="Email" htmlFor="email">
            <Input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <InlineError message={error} />
          <Button type="submit" loading={busy} size="lg" className="w-full">
            Send reset link
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

/** The emailed link carries the token in the URL fragment (#token=...), which is never sent to a server. */
function readResetToken(): string {
  return new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '';
}

export function ResetPasswordPage() {
  const { resetPassword } = useAuth();
  const navigate = useNavigate();
  const [token] = useState(readResetToken);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // Keep the token out of the address bar and browser history once it has been read.
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname);
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password.length < 8) return setError('Use at least 8 characters for your password.');
    if (password !== confirm) return setError("The two passwords don't match.");
    setBusy(true);
    setError(null);
    try {
      await resetPassword(token, password);
      navigate('/');
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  }

  const footer = (
    <>
      Need a new link?{' '}
      <Link to="/forgot-password" viewTransition className={linkClass}>
        Ask again
      </Link>
    </>
  );
  if (!token) {
    return (
      <AuthShell title="Link missing" footer={footer}>
        <p className="text-[15px]">
          This page needs the link from your reset email. Open the email and tap the link again.
        </p>
      </AuthShell>
    );
  }
  return (
    <AuthShell title="New password" footer={footer}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="New password" htmlFor="new-password" hint="At least 8 characters. Signs out your other devices.">
          <Input
            id="new-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <Field label="Type it again" htmlFor="confirm-password">
          <Input
            id="confirm-password"
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </Field>
        <InlineError message={error} />
        <Button type="submit" loading={busy} size="lg" className="w-full">
          Save and sign in
        </Button>
      </form>
    </AuthShell>
  );
}
