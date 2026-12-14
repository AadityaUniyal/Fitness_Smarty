import { CircleUserRound, Gauge, House, LineChart, PlusCircle } from 'lucide-react';
import { Suspense } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth, useUser } from '@/lib/auth';
import { cx, Spinner } from './ui';

const NAV = [
  { to: '/', label: 'Today', icon: House, end: true },
  { to: '/log', label: 'Log food', icon: PlusCircle },
  { to: '/coach', label: 'Coach', icon: Gauge },
  { to: '/progress', label: 'Progress', icon: LineChart },
  { to: '/profile', label: 'Profile', icon: CircleUserRound },
];

export function Logo() {
  return (
    <span className="flex items-center gap-2 text-lg font-semibold tracking-tight text-stone-900">
      <img src="/favicon.svg" alt="" className="size-7" />
      Smarty
    </span>
  );
}

function DemoBanner() {
  const { signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <div className="border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-950">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2">
        <p>
          <strong className="font-semibold">Demo account.</strong> The 8 weeks of food logs and weigh-ins are simulated.
          Everything is deleted after 24 hours.
        </p>
        <button
          type="button"
          className="font-medium underline underline-offset-2 hover:text-amber-800"
          onClick={() => {
            signOut();
            navigate('/register');
          }}
        >
          Create a real account
        </button>
      </div>
    </div>
  );
}

export function AppLayout() {
  const user = useUser();
  return (
    <div className="min-h-dvh">
      {user.is_demo && <DemoBanner />}
      <div className="mx-auto flex max-w-5xl">
        <aside className="sticky top-0 hidden h-dvh w-56 shrink-0 flex-col gap-6 border-r border-stone-200 px-4 py-6 md:flex">
          <Logo />
          <nav aria-label="Main" className="flex flex-col gap-1">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cx(
                    'flex items-center gap-3 rounded-lg px-3 py-2 text-[15px] font-medium transition-colors',
                    isActive ? 'bg-teal-50 text-teal-800' : 'text-stone-700 hover:bg-stone-100',
                  )
                }
              >
                <Icon className="size-5" aria-hidden />
                {label}
              </NavLink>
            ))}
          </nav>
        </aside>
        <main className="min-w-0 flex-1 px-4 pt-6 pb-28 sm:px-6 md:pb-12">
          <div className="mb-6 md:hidden">
            <Logo />
          </div>
          <Suspense fallback={<Spinner />}>
            <Outlet />
          </Suspense>
        </main>
      </div>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 border-t border-stone-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
      >
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cx(
                'flex flex-col items-center gap-0.5 py-2 text-xs font-medium',
                isActive ? 'text-teal-700' : 'text-stone-600',
              )
            }
          >
            <Icon className="size-5" aria-hidden />
            {label === 'Log food' ? 'Log' : label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
