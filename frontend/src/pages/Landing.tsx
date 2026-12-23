import { ArrowDown, ArrowRight, Moon, Sparkles, X } from 'lucide-react';
import { Suspense, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { DayStory } from '@/components/DayStory';
import { SplitShowcase, Spotlight, StreakWall } from '@/components/LandingExtras';
import { Logo, LogoMark } from '@/components/Layout';
import { CountUp, Reveal, useScrollProgress } from '@/components/motion';
import { Button, ButtonLink } from '@/components/ui';
import { messageOf, warmUpServer } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { CLAIMS, ENGINEERING, type Stat } from '@/lib/claims';
import { lazyRetry } from '@/lib/lazyRetry';

const Hero3D = lazyRetry(() => import('@/components/Hero3D'));

// Each phrase was run through the parser and comes back with the right foods.
const PHRASES = ['poha with curd and chai', '1 plate rajma chawal', 'ek glass doodh', 'do paratha aur dahi', '3 idli sambar', 'chole bhature', 'masala dosa'];

export function Landing() {
  const { startDemo } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  // The free server sleeps; start waking it while the visitor reads, so sign-in or the demo is quick.
  useEffect(warmUpServer, []);
  const [error, setError] = useState<string | null>(null);
  const page = useScrollProgress<HTMLElement>();

  async function tryDemo() {
    setBusy(true);
    setError(null);
    try {
      await startDemo();
      navigate('/');
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  }

  return (
    <div className="grain overflow-x-clip bg-bg">
      <div
        className="fixed inset-x-0 top-0 z-40 h-0.5 origin-left bg-lime"
        style={{ transform: `scaleX(${page.progress})` }}
        aria-hidden
      />
      <header className="fixed inset-x-0 top-0 z-30">
        <div className="mx-auto mt-3 flex h-14 max-w-6xl items-center justify-between rounded-full border border-line bg-bg/60 px-4 backdrop-blur-xl sm:px-6">
          <Logo />
          <nav className="flex items-center gap-1 sm:gap-2">
            <Link to="/login" viewTransition className="rounded-full px-3 py-1.5 text-sm font-bold tracking-wide text-muted uppercase hover:text-fg">
              Sign in
            </Link>
            <Button size="sm" onClick={tryDemo} loading={busy}>
              Try the demo
            </Button>
          </nav>
        </div>
      </header>

      <Hero onDemo={tryDemo} busy={busy} />
      <Marquee />
      <DayStory />
      <SplitShowcase />
      <StreakWall />
      <SakhiTeaser />
      <Proof />
      <UnderTheHood />
      <FinalCta onDemo={tryDemo} busy={busy} />
      {error && <Toast message={error} onClose={() => setError(null)} />}

      <footer className="border-t border-line px-4 py-10 text-center text-sm text-muted">
        <p>
          Food data: Indian Nutrient Databank (INDB) and USDA FoodData Central (SR Legacy). Smarty is a student project,
          not medical advice.
        </p>
        <p className="mt-2">
          <Link to="/privacy" className="font-bold text-fg underline underline-offset-4">
            Privacy: what Smarty stores and where
          </Link>
        </p>
      </footer>
    </div>
  );
}

// The demo can be started from several places on a long page, so its error is a fixed toast.
function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div
      role="alert"
      className="animate-pop-in fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-start gap-3 rounded-2xl border border-line bg-tomato-soft p-4 shadow-lift"
    >
      <p className="flex-1 font-semibold">Couldn’t open the demo: {message}</p>
      <button type="button" onClick={onClose} aria-label="Dismiss" className="rounded-full p-1 hover:bg-fg/10">
        <X className="size-5" aria-hidden />
      </button>
    </div>
  );
}

// ── Hero ───────────────────────────────────────────────────────────────────
function Hero({ onDemo, busy }: { onDemo: () => void; busy: boolean }) {
  const { ref, progress } = useScrollProgress<HTMLElement>();
  // As the hero scrolls away, the headline drifts up and fades: the start of the story.
  const leave = Math.max(0, progress - 0.5) * 2;
  return (
    <section ref={ref} className="hero-glow relative flex min-h-[100svh] items-center overflow-hidden">
      <span className="aurora -top-32 -left-24 size-[28rem] bg-lime/40" aria-hidden />
      <span className="aurora right-0 bottom-0 size-[32rem] bg-blue/40" style={{ animationDelay: '-6s' }} aria-hidden />
      <span className="aurora top-1/3 left-1/2 size-[22rem] bg-pink/30" style={{ animationDelay: '-12s' }} aria-hidden />
      <Suspense fallback={null}>
        <Hero3D className="absolute inset-0 opacity-90 md:left-1/3" />
      </Suspense>
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-bg via-bg/70 to-transparent md:via-bg/40" />
      <div
        className="relative mx-auto w-full max-w-6xl px-4 pt-28 pb-20 sm:px-6"
        style={{ transform: `translateY(${leave * -60}px)`, opacity: 1 - leave * 0.9 }}
      >
        <div className="flex items-center gap-3">
          <LogoMark size={44} className="logo-build drop-shadow-[0_0_24px_rgb(212_255_58/0.35)]" />
          <p className="hero-in text-xs font-bold tracking-[0.3em] text-lime uppercase" style={{ animationDelay: '0.1s' }}>
            Gym trainer + diet planner
          </p>
        </div>
        <h1 className="font-display mt-5 text-[clamp(4.2rem,14vw,11rem)]">
          <span className="hero-in block" style={{ animationDelay: '0.2s' }}>
            Train.
          </span>
          <span className="hero-in block" style={{ animationDelay: '0.35s' }}>
            Eat.
          </span>
          <span className="hero-in block text-lime" style={{ animationDelay: '0.5s' }}>
            Adapt.
          </span>
        </h1>
        <p className="hero-in mt-6 max-w-md text-lg leading-relaxed text-muted" style={{ animationDelay: '0.65s' }}>
          Smarty builds your workouts, plans your Indian meals, and adjusts both from what you lift, eat and weigh.
        </p>
        <div className="hero-in mt-9 flex flex-wrap items-center gap-3" style={{ animationDelay: '0.8s' }}>
          <Button size="lg" onClick={onDemo} loading={busy}>
            Try the demo <ArrowRight className="size-5" aria-hidden />
          </Button>
          <ButtonLink to="/register" variant="secondary" size="lg">
            Create an account
          </ButtonLink>
        </div>
        <p className="hero-in mt-4 text-sm text-muted" style={{ animationDelay: '0.9s' }}>
          The demo opens an account with 8 weeks of simulated history. No sign-up.
        </p>
      </div>
      <a
        href="#day"
        className="absolute bottom-6 left-1/2 flex -translate-x-1/2 flex-col items-center gap-1 text-xs font-bold tracking-[0.2em] text-muted uppercase hover:text-fg"
      >
        Scroll
        <ArrowDown className="size-4 animate-bounce" aria-hidden />
      </a>
    </section>
  );
}

function Marquee() {
  const items = [...PHRASES, ...PHRASES];
  return (
    <div className="overflow-hidden border-y border-line bg-surface py-5" aria-hidden>
      <div className="animate-marquee flex w-max gap-10 whitespace-nowrap">
        {items.map((p, i) => (
          <span key={i} className="font-display flex items-center gap-10 text-3xl text-fg/80">
            {p}
            <span className="size-2 rounded-full bg-lime" />
          </span>
        ))}
      </div>
    </div>
  );
}

// ── Sakhi ──────────────────────────────────────────────────────────────────
function SakhiTeaser() {
  return (
    <section className="border-b border-line px-4 py-24 sm:px-6">
      <Reveal variant="scale" className="mx-auto max-w-6xl">
        <div className="relative overflow-hidden rounded-[2rem] border border-line bg-moon-soft p-8 sm:p-12">
          <div className="pointer-events-none absolute -top-24 -right-24 size-80 rounded-full bg-moon/20 blur-3xl" aria-hidden />
          <p className="flex items-center gap-2 text-xs font-bold tracking-[0.3em] text-moon uppercase">
            <Moon className="size-4" aria-hidden /> For women · Sakhi
          </p>
          <h2 className="font-display mt-4 max-w-3xl text-5xl sm:text-6xl">
            Every feature, plus your cycle, iron and life stage built in.
          </h2>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">
            Iron, calcium and folate from your meals against ICMR-NIN needs, food suggestions that close the gaps, a
            next-period prediction encrypted in your browser, and pregnancy and breastfeeding rules for the coach.
          </p>
        </div>
      </Reveal>
    </section>
  );
}

// ── Proof ──────────────────────────────────────────────────────────────────
function Proof() {
  const stats: Stat[] = [CLAIMS.parser, CLAIMS.planner, CLAIMS.foods, CLAIMS.flaggedStat];
  return (
    <section className="border-b border-line px-4 py-24 sm:px-6">
      <div className="mx-auto max-w-6xl">
        <Reveal>
          <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">The numbers, with their limits</p>
          <h2 className="font-display mt-4 max-w-3xl text-6xl">Tested before it ships</h2>
        </Reveal>
        <div className="mt-12 grid gap-px overflow-hidden rounded-3xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((s, i) => (
            <Reveal key={s.label} delay={i * 80} className="bg-surface p-6">
              <p className="font-display text-6xl text-lime">
                <CountUp value={s.value} decimals={s.decimals} suffix={s.suffix} />
              </p>
              <p className="mt-2 font-bold">{s.label}</p>
              <p className="mt-3 text-sm leading-relaxed text-muted">{s.footnote}</p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

function UnderTheHood() {
  return (
    <section className="border-b border-line px-4 py-24 sm:px-6">
      <div className="mx-auto max-w-6xl">
        <Reveal>
          <p className="flex items-center gap-2 text-xs font-bold tracking-[0.3em] text-lime uppercase">
            <Sparkles className="size-4" aria-hidden /> Under the hood
          </p>
          <h2 className="font-display mt-4 text-6xl">Built like a real product</h2>
        </Reveal>
        <div className="mt-12 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {ENGINEERING.map((e, i) => (
            <Reveal
              key={e.title}
              delay={(i % 3) * 80}
              className={
                i === ENGINEERING.length - 1
                  ? `${ENGINEERING.length % 2 === 1 ? 'md:col-span-2' : ''} ${ENGINEERING.length % 3 === 1 ? 'lg:col-span-3' : ''}`
                  : undefined
              }
            >
              <Spotlight className="h-full rounded-3xl border border-line bg-surface p-6 hover:border-lime/40">
                <p className="text-lg font-bold">{e.title}</p>
                <p className="mt-2 text-[15px] leading-relaxed text-muted">{e.body}</p>
              </Spotlight>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

function FinalCta({ onDemo, busy }: { onDemo: () => void; busy: boolean }) {
  return (
    <section className="hero-glow relative overflow-hidden px-4 py-32 text-center sm:px-6">
      <Reveal variant="scale">
        <LogoMark size={84} className="logo-float mx-auto mb-10 drop-shadow-[0_0_40px_rgb(212_255_58/0.45)]" />
      </Reveal>
      <Reveal>
        <h2 className="font-display mx-auto max-w-4xl text-[clamp(3.5rem,10vw,8rem)]">
          Your next set <span className="text-lime">starts here</span>
        </h2>
      </Reveal>
      <Reveal delay={120}>
        <div className="mt-10 flex flex-wrap justify-center gap-3">
          <Button size="lg" onClick={onDemo} loading={busy}>
            Try the demo <ArrowRight className="size-5" aria-hidden />
          </Button>
          <ButtonLink to="/register" variant="secondary" size="lg">
            Create an account
          </ButtonLink>
        </div>
      </Reveal>
    </section>
  );
}
