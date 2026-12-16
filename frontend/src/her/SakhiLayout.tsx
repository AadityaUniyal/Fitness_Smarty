import { ArrowLeft } from 'lucide-react';
import { Suspense } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { cx, ErrorBoundary } from '@/components/ui';
import { api } from '@/lib/api';
import { useAsync } from '@/lib/useAsync';
import { Chandni } from './Chandni';
import { pillClass, SakhiError, SakhiLoading, SoftCard } from './parts';
import './sakhi.css';

const NAV = [
  { to: '/her', label: 'Home', end: true },
  { to: '/her/nourish', label: 'Nourish', end: false },
  { to: '/her/cycle', label: 'Cycle', end: false },
  { to: '/her/patterns', label: 'Meals', end: false },
  { to: '/her/baby', label: 'Baby', end: false },
];

/** Sakhi, the women's section: its own header, look and gate, outside Smarty's layout. */
export function SakhiLayout() {
  const { pathname } = useLocation();
  // The server decides who may open Sakhi; this asks once per visit and every Sakhi request checks again.
  const status = useAsync(api.herStatus);

  return (
    <div className="sakhi min-h-dvh">
      <header className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-5 pt-6 sm:px-8">
        <Link to="/her" className="flex items-center gap-2" aria-label="Sakhi home">
          <Chandni size={44} title="" />
          <span className="sakhi-display text-3xl font-semibold">Sakhi</span>
        </Link>
        <Link to="/" className="flex items-center gap-1.5 text-sm font-medium text-plum-soft hover:text-plum">
          <ArrowLeft className="size-4" aria-hidden />
          Back to Smarty
        </Link>
        {status.data?.eligible && (
          <nav aria-label="Sakhi" className="flex w-full gap-1 rounded-full bg-white/60 p-1 shadow-soft sm:w-auto">
            {NAV.map(({ to, label, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cx(
                    'flex-1 rounded-full px-2.5 py-1.5 text-center text-sm font-semibold transition-colors sm:flex-none sm:px-5 sm:text-[15px]',
                    isActive ? 'bg-plum text-blush' : 'text-plum-soft hover:text-plum',
                  )
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
        )}
      </header>

      <main className="mx-auto max-w-4xl px-5 pt-10 pb-16 sm:px-8">
        {status.loading && !status.data ? (
          <SakhiLoading label="Opening Sakhi" />
        ) : status.error && !status.data ? (
          <SakhiError message={status.error} onRetry={status.reload} />
        ) : status.data && !status.data.eligible ? (
          <NotOpen reason={status.data.reason} />
        ) : (
          <ErrorBoundary resetKey={pathname}>
            <Suspense fallback={<SakhiLoading />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        )}
      </main>

      <footer className="mx-auto max-w-4xl px-5 pb-10 text-sm leading-relaxed text-plum-soft sm:px-8">
        Sakhi gives food and nutrition information, not medical advice. If you are pregnant, breastfeeding, or have a
        health condition, check your targets with a doctor or dietitian.
      </footer>
    </div>
  );
}

function NotOpen({ reason }: { reason: string | null }) {
  return (
    <SoftCard className="mx-auto max-w-lg text-center">
      <Chandni mood="thinking" size={88} className="mx-auto" />
      <h1 className="sakhi-display mt-4 text-3xl font-semibold">Sakhi isn't open for you</h1>
      <p className="mt-3 text-plum-soft">{reason ?? 'This section is for adult women.'}</p>
      <p className="mt-2 text-sm text-plum-soft">
        Sakhi uses the sex and birth year in your profile. If they're wrong, you can change them on the Me page.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <Link to="/me" className={pillClass('primary')}>
          Open my profile
        </Link>
        <Link to="/" className={pillClass('quiet')}>
          Back to Smarty
        </Link>
      </div>
    </SoftCard>
  );
}
