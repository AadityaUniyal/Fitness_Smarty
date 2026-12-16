import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { Button, Field, InlineError, Input } from '@/components/ui';
import { messageOf } from '@/lib/api';
import { useAuth } from '@/lib/auth';

export function AuthShell({
  title,
  children,
  footer,
}: {
  title: string;
  children: ReactNode;
  footer: ReactNode;
}) {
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

const linkClass = 'font-bold text-lime underline decoration-lime/40 decoration-2 underline-offset-4 hover:decoration-lime';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate('/');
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
      <form onSubmit={submit} className="space-y-4">
        <Field label="Email" htmlFor="email">
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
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
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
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
      <form onSubmit={submit} className="space-y-4">
        <Field label="Your name" htmlFor="name">
          <Input id="name" autoComplete="given-name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Email" htmlFor="email">
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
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
