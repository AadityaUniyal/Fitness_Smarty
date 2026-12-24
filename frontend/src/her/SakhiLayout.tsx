import { Moon, Sparkles } from 'lucide-react';
import { Link, NavLink, Outlet } from 'react-router-dom';
import { DiscreetToggle } from '@/components/Discreet';
import { cx } from '@/components/ui';
import { api } from '@/lib/api';
import { DISCREET_NAME, useDiscreet } from '@/lib/discreet';
import { useAsync } from '@/lib/useAsync';
import { Chandni } from './Chandni';
import { pillClass, SakhiError, SakhiLoading, SoftCard } from './parts';
import './sakhi.css';

const NAV = [
  { to: '/her', label: 'Overview', end: true },
  { to: '/her/cycle', label: 'Cycle', end: false },
  { to: '/her/nourish', label: 'Nourish', end: false },
  { to: '/her/patterns', label: 'Meals', end: false },
  { to: '/her/stage', label: 'Stage', end: false },
];

/** Sakhi, the women's section: a tab row and a gate inside Smarty's own layout, with a moon-violet accent. */
export function SakhiLayout() {
  // The server decides who may open Sakhi; this asks once per visit and every Sakhi request checks again.
  const status = useAsync(api.herStatus);
  const discreet = useDiscreet();

  return (
    <div className="sakhi space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/her"
          viewTransition
          className="flex items-center gap-2"
          aria-label={`${discreet ? DISCREET_NAME : 'Sakhi'} overview`}
        >
          {discreet ? (
            <Sparkles className="size-6 text-moon" aria-hidden />
          ) : (
            <Moon className="size-6 text-moon" aria-hidden />
          )}
          <span className="font-display text-3xl">
            {discreet ? DISCREET_NAME : 'Sakhi'}
            <span className="text-moon">.</span>
          </span>
        </Link>
        {status.data?.eligible && (
          <nav
            aria-label="Sakhi"
            className="-mx-1 flex w-full gap-1 overflow-x-auto rounded-full border border-line bg-surface p-1 sm:mx-0 sm:w-auto"
          >
            {NAV.map(({ to, label, end }) => ({
              to,
              end,
              label: discreet && to === '/her/cycle' ? 'Tracker' : label,
            })).map(({ to, label, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                viewTransition
                className={({ isActive }) =>
                  cx(
                    'flex-1 rounded-full px-2 py-1.5 text-center text-xs font-bold tracking-wide whitespace-nowrap uppercase transition-colors sm:flex-none sm:px-4 sm:text-sm',
                    isActive ? 'bg-moon text-night' : 'text-muted hover:text-fg',
                  )
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
        )}
      </div>

      <div>
        {status.loading && !status.data ? (
          <SakhiLoading label="Opening Sakhi" />
        ) : status.error && !status.data ? (
          <SakhiError message={status.error} onRetry={status.reload} />
        ) : status.data && !status.data.eligible ? (
          <NotOpen reason={status.data.reason} />
        ) : (
          <Outlet />
        )}
      </div>

      {status.data?.eligible && (
        <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3">
          <DiscreetToggle />
          <p className="min-w-0 flex-1 text-sm text-muted">
            {discreet
              ? 'On for this device: a neutral name in the menu, no cycle details outside this section, predictions blurred until you tap, and the vault locks whenever you leave the tab.'
              : 'For a shared phone or a screen others can see. Saved on this device only.'}
          </p>
        </div>
      )}

      <p className="border-t border-line pt-5 text-sm leading-relaxed text-muted">
        {discreet ? 'This section gives' : 'Sakhi gives'} food and nutrition information, not medical advice. If you are
        pregnant, breastfeeding, or have a health condition, check your targets with a doctor or dietitian.
      </p>
    </div>
  );
}

function NotOpen({ reason }: { reason: string | null }) {
  return (
    <SoftCard className="mx-auto max-w-lg text-center">
      <Chandni mood="thinking" size={88} className="mx-auto" />
      <h1 className="sakhi-display mt-4 text-3xl">Sakhi isn't open for you</h1>
      <p className="mt-3 text-muted">{reason ?? 'This section is for adult women.'}</p>
      <p className="mt-2 text-sm text-muted">
        Sakhi uses the sex and birth year in your profile. If they're wrong, you can change them on the Me page.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-2">
        <Link to="/me" className={pillClass('primary')}>
          Open my profile
        </Link>
        <Link to="/" className={pillClass('quiet')}>
          Back to Home
        </Link>
      </div>
    </SoftCard>
  );
}
