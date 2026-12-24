import {
  ChartLine,
  CircleUserRound,
  CloudOff,
  Dumbbell,
  House,
  Moon,
  Plus,
  RefreshCw,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { lockVault } from '@/her/cycle/vault';
import { canOpenSakhi } from '@/her/eligibility';
import { useUser } from '@/lib/auth';
import { DISCREET_NAME, useDiscreet } from '@/lib/discreet';
import { outbox } from '@/lib/outbox';
import { useOnline, usePendingMeals } from '@/lib/sync';
import { useSignOut } from './SignOut';
import { cx, ErrorBoundary, PageSkeleton } from './ui';

const NAV = [
  { to: '/', label: 'Home', icon: House, end: true },
  { to: '/eat', label: 'Eat', icon: UtensilsCrossed, end: false },
  { to: '/train', label: 'Train', icon: Dumbbell, end: false },
  { to: '/progress', label: 'Progress', icon: ChartLine, end: false },
];
const ME = { to: '/me', label: 'Me', icon: CircleUserRound, end: false };
// Phones: Home, Eat, Log (centre), Train, Progress; Me opens from the avatar in the header.
const DESKTOP_NAV = [...NAV, ME];

/** Three nested arcs (the goal rings) and a condensed wordmark. */
/** Smarty's S: the letter crossed by a dumbbell bar, for "diet planner + gym trainer". Same art as /favicon.svg. */
const S_PATH =
  'M21.9 11c-.9-2.3-3.3-3.4-5.9-3.4-3.4 0-5.9 1.8-5.9 4.4 0 2.4 2 3.4 5.9 4 3.9.6 5.9 1.6 5.9 4 0 2.6-2.5 4.4-5.9 4.4-2.7 0-5.1-1.1-6-3.4';

export function LogoMark({ size = 30, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className={className}>
      <rect className="lm-tile" width="32" height="32" rx="9" fill="#c6f432" />
      <rect className="lm-bar" x="5.5" y="14.7" width="21" height="2.6" rx="1.3" fill="#0b0b0c" />
      <rect className="lm-plate-l" x="3.3" y="11.6" width="3.4" height="8.8" rx="1.5" fill="#ff5ca8" />
      <rect className="lm-plate-r" x="25.3" y="11.6" width="3.4" height="8.8" rx="1.5" fill="#ff5ca8" />
      <path
        className="lm-s"
        pathLength={1}
        d={S_PATH}
        fill="none"
        stroke="#c6f432"
        strokeWidth="6.4"
        strokeLinecap="round"
      />
      <path
        className="lm-s"
        pathLength={1}
        d={S_PATH}
        fill="none"
        stroke="#0b0b0c"
        strokeWidth="3.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Logo({ size = 30 }: { size?: number }) {
  return (
    <span className="flex items-center gap-2.5 text-fg">
      <LogoMark size={size} />
      <span className="font-display text-[1.65rem] leading-none tracking-wide">Smarty</span>
    </span>
  );
}

function DemoBanner() {
  const navigate = useNavigate();
  const { requestSignOut, signOutDialog } = useSignOut(() => navigate('/register'));
  return (
    <div className="bg-sun px-4 py-2 text-sm text-night">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2">
        <p>
          <strong className="font-extrabold">Demo account.</strong> The 8 weeks of logs and weigh-ins are simulated and
          deleted after 24 hours.
        </p>
        <button type="button" className="font-bold underline underline-offset-2" onClick={requestSignOut}>
          Create a real account
        </button>
      </div>
      {signOutDialog}
    </div>
  );
}

/** Offline and sync state, so a person always knows whether their meals have reached the server. */
function SyncStatus() {
  const online = useOnline();
  const pending = usePendingMeals();
  const [dropped, setDropped] = useState<string | null>(null);

  useEffect(
    () => outbox.on('dropped', (meal, reason) => setDropped(`Couldn't save ${meal.label.toLowerCase()}: ${reason}`)),
    [],
  );

  if (dropped) {
    return (
      <div role="alert" className="border-b border-line bg-tomato-soft px-4 py-2 text-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3">
          <p className="font-semibold">{dropped}. Please log it again.</p>
          <button type="button" className="font-bold underline" onClick={() => setDropped(null)}>
            OK
          </button>
        </div>
      </div>
    );
  }
  if (online && pending.length === 0) return null;
  const waiting = pending.length === 1 ? '1 meal is' : `${pending.length} meals are`;
  return (
    <div role="status" className="border-b border-line bg-blue-soft px-4 py-2 text-sm">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-3 gap-y-1">
        {online ? <RefreshCw className="size-4" aria-hidden /> : <CloudOff className="size-4" aria-hidden />}
        <p className="flex-1 font-semibold">
          {online
            ? `${waiting} saved on this device, waiting to reach the server.`
            : pending.length
              ? `You're offline. ${waiting} saved on this device and will sync when you're back.`
              : "You're offline. Showing what was saved on this device; meals you log will sync later."}
        </p>
        {pending.length > 0 && (
          <button
            type="button"
            className="font-bold underline underline-offset-2"
            onClick={() => void outbox.retryNow()}
          >
            Retry now
          </button>
        )}
      </div>
    </div>
  );
}

const navItem = (isActive: boolean) =>
  cx(
    'relative z-10 flex items-center gap-2 rounded-full px-4 py-1.5 text-sm font-bold tracking-wide uppercase transition-colors',
    isActive ? 'text-fg' : 'text-muted hover:text-fg',
  );

/** The pill behind the active desktop tab, which slides to the new tab instead of jumping. */
function useNavPill(pathname: string) {
  const navRef = useRef<HTMLElement | null>(null);
  const [pill, setPill] = useState<{ left: number; width: number } | null>(null);
  useLayoutEffect(() => {
    const measure = () => {
      const active = navRef.current?.querySelector<HTMLElement>('[data-tab][aria-current="page"]');
      setPill(active ? { left: active.offsetLeft, width: active.offsetWidth } : null);
    };
    measure();
    window.addEventListener('resize', measure);
    // The web font usually arrives after the first layout and changes every tab's width, so measure again then and
    // whenever the nav itself changes size; otherwise a fresh load leaves the pill where the fallback font put it.
    let live = true;
    void document.fonts?.ready.then(() => live && measure());
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    if (navRef.current) observer?.observe(navRef.current);
    return () => {
      live = false;
      window.removeEventListener('resize', measure);
      observer?.disconnect();
    };
  }, [pathname]);
  return { navRef, pill };
}

/** Discreet mode locks the cycle vault whenever the tab is hidden (switching apps, locking the phone). */
function useLockWhenHidden(on: boolean) {
  useEffect(() => {
    if (!on) return;
    const onHide = () => document.visibilityState === 'hidden' && lockVault();
    document.addEventListener('visibilitychange', onHide);
    return () => document.removeEventListener('visibilitychange', onHide);
  }, [on]);
}

export function AppLayout() {
  const user = useUser();
  const { pathname } = useLocation();
  const { navRef, pill } = useNavPill(pathname);
  const discreet = useDiscreet();
  const SakhiIcon = discreet ? Sparkles : Moon;
  const sakhiName = discreet ? DISCREET_NAME : 'Sakhi';
  useLockWhenHidden(discreet);
  return (
    <div className="app-glow min-h-dvh">
      {user.is_demo && <DemoBanner />}
      <header className="vt-header sticky top-0 z-20 border-b border-line bg-bg/75 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4 sm:px-6">
          <Link to="/" viewTransition aria-label="Smarty, home">
            <Logo />
          </Link>
          <nav ref={navRef} aria-label="Main" className="relative hidden items-center gap-1 md:flex">
            <span
              aria-hidden
              className={cx(
                'absolute top-1/2 h-8 -translate-y-1/2 rounded-full bg-fg/10 transition-[left,width,opacity] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)]',
                pill ? 'opacity-100' : 'opacity-0',
              )}
              style={pill ? { left: pill.left, width: pill.width } : undefined}
            />
            {DESKTOP_NAV.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                viewTransition
                data-tab
                className={({ isActive }) => navItem(isActive)}
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </NavLink>
            ))}
            {canOpenSakhi(user) && (
              <NavLink
                to="/her"
                viewTransition
                data-tab
                className={({ isActive }) => cx(navItem(isActive), isActive && 'text-moon')}
              >
                <SakhiIcon className="size-4" aria-hidden />
                {sakhiName}
              </NavLink>
            )}
            <NavLink
              to="/log"
              viewTransition
              className={({ isActive }) =>
                cx(
                  'press ml-3 flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-bold tracking-wide uppercase',
                  'bg-lime text-night hover:shadow-glow',
                  isActive && 'ring-2 ring-fg/70 ring-offset-2 ring-offset-night',
                )
              }
            >
              <Plus className="size-4" strokeWidth={3} aria-hidden />
              Log food
            </NavLink>
          </nav>
          <div className="flex items-center gap-2 md:hidden">
            {canOpenSakhi(user) && (
              <NavLink
                to="/her"
                viewTransition
                aria-label={sakhiName}
                className={({ isActive }) =>
                  cx(
                    'flex size-10 items-center justify-center rounded-full border',
                    isActive ? 'border-moon bg-moon text-night' : 'border-line bg-raised text-moon',
                  )
                }
              >
                <SakhiIcon className="size-5" aria-hidden />
              </NavLink>
            )}
            <NavLink
              to="/me"
              viewTransition
              aria-label="Me: profile and settings"
              className={({ isActive }) =>
                cx(
                  'flex size-10 items-center justify-center rounded-full border text-sm font-extrabold uppercase',
                  isActive ? 'border-lime bg-lime text-night' : 'border-line bg-raised text-fg',
                )
              }
            >
              {user.name.trim().charAt(0) || <CircleUserRound className="size-5" aria-hidden />}
            </NavLink>
          </div>
        </div>
        <SyncStatus />
      </header>

      <main className="mx-auto max-w-5xl px-4 pt-6 pb-32 sm:px-6 md:pb-16">
        <ErrorBoundary resetKey={pathname}>
          <Suspense fallback={<PageSkeleton />}>
            <div className="page-in">
              <Outlet />
            </div>
          </Suspense>
        </ErrorBoundary>
      </main>

      <nav
        aria-label="Main"
        className="vt-tabbar fixed inset-x-3 bottom-3 z-20 grid grid-cols-5 items-end rounded-[1.75rem] border border-line bg-surface/85 px-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] shadow-lift backdrop-blur-xl md:hidden"
      >
        {[NAV[0], NAV[1], { to: '/log', label: 'Log', icon: Plus, end: false }, NAV[2], NAV[3]].map(
          ({ to, label, icon: Icon, end }) =>
            to === '/log' ? (
              <NavLink
                key={to}
                to={to}
                viewTransition
                aria-label="Log food"
                className="flex flex-col items-center pb-1"
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={cx(
                        'press -mt-6 flex size-14 items-center justify-center rounded-full shadow-glow',
                        'bg-lime text-night',
                        isActive && 'ring-2 ring-fg/70 ring-offset-2 ring-offset-night',
                      )}
                    >
                      <Icon className="size-7" strokeWidth={3} aria-hidden />
                    </span>
                    <span className="text-xs font-bold">{label}</span>
                  </>
                )}
              </NavLink>
            ) : (
              <NavLink
                key={to}
                to={to}
                end={end}
                viewTransition
                className={({ isActive }) =>
                  cx('flex flex-col items-center gap-0.5 py-2 text-xs font-bold', isActive ? 'text-fg' : 'text-muted')
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={cx(
                        'rounded-full px-3 py-0.5 transition-all duration-300',
                        isActive ? 'scale-105 bg-fg/12 text-lime' : 'scale-100',
                      )}
                    >
                      <Icon className="size-5" strokeWidth={isActive ? 2.5 : 2} aria-hidden />
                    </span>
                    {label}
                  </>
                )}
              </NavLink>
            ),
        )}
      </nav>
    </div>
  );
}
