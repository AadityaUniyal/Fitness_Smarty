import { ArrowDown, ArrowRight, Check, Dumbbell, Moon, Sparkles, UtensilsCrossed, X } from 'lucide-react';
import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ActivityRings } from '@/components/ActivityRings';
import { Logo } from '@/components/Layout';
import { CountUp, Reveal, useInView, useScrollProgress, useTypewriter } from '@/components/motion';
import { Button, ButtonLink, cx } from '@/components/ui';
import { messageOf, warmUpServer } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { CLAIMS, ENGINEERING, type Stat } from '@/lib/claims';

const Hero3D = lazy(() => import('@/components/Hero3D'));

// A real parse from the app, shown as a static example.
const EXAMPLE_TEXT = '2 roti, ek katori dal aur thoda chawal';
const EXAMPLE = [
  { said: '2 roti', food: 'Chapati/Roti', amount: '2 × 36 g', kcal: 146, guess: false },
  { said: 'ek katori dal', food: 'Washed moong dal', amount: '1 katori ≈ 150 g', kcal: 75, guess: false },
  { said: 'thoda chawal', food: 'Boiled rice', amount: 'half plate ≈ 150 g', kcal: 176, guess: true },
];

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
    <div className="overflow-x-clip bg-bg">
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
      <Chapter
        number="01"
        kicker="Train"
        title={<>A coach in your pocket</>}
        body="Pick an aim (muscle, strength, fat loss or fitness), your days, your time and your kit. Smarty builds the week from 36 exercises and tells you the weight for every set, from how hard your last session felt."
        points={['Next weight from your reps in reserve', 'Weekly sets per muscle, trimmed to fit your time', 'Rate an exercise “pain” and it’s gone for good']}
        visual={<WorkoutMock />}
      />
      <Chapter
        number="02"
        kicker="Eat"
        title={<>Bolo, kya khaaya?</>}
        body="Type a meal the way you’d say it. Smarty finds each dish in the Indian Nutrient Databank, works out the katori and the plate, and plans tomorrow’s meals around your targets with foods you already eat."
        points={['Hinglish meal reading, checked before saving', 'Daily meal plans for your calories and protein', '“Ask AI” only when the reader can’t find a food']}
        visual={<ParseMock />}
        flip
      />
      <Chapter
        number="03"
        kicker="Adapt"
        title={<>It learns what you burn</>}
        body="Every Monday Smarty compares your weight trend with what you logged, estimates what you really burn, and resets your target. Three rings show the day at a glance."
        points={['A burn estimate with its uncertainty', 'An 8-week weight forecast with an honest band', 'Works offline; syncs each meal exactly once']}
        visual={<RingsMock />}
      />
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
      <Suspense fallback={null}>
        <Hero3D className="absolute inset-0 opacity-90 md:left-1/3" />
      </Suspense>
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-bg via-bg/70 to-transparent md:via-bg/40" />
      <div
        className="relative mx-auto w-full max-w-6xl px-4 pt-28 pb-20 sm:px-6"
        style={{ transform: `translateY(${leave * -60}px)`, opacity: 1 - leave * 0.9 }}
      >
        <p className="hero-in text-xs font-bold tracking-[0.3em] text-lime uppercase" style={{ animationDelay: '0.1s' }}>
          Gym trainer + diet planner
        </p>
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
        href="#chapter-01"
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

// ── Story chapters ─────────────────────────────────────────────────────────
function Chapter({
  number,
  kicker,
  title,
  body,
  points,
  visual,
  flip = false,
}: {
  number: string;
  kicker: string;
  title: ReactNode;
  body: string;
  points: string[];
  visual: ReactNode;
  flip?: boolean;
}) {
  const { ref, progress } = useScrollProgress<HTMLElement>();
  // The big chapter number slides across as the chapter passes: a quiet parallax.
  const drift = (progress - 0.5) * 120;
  return (
    <section ref={ref} id={`chapter-${number}`} className="relative overflow-hidden border-b border-line py-24 sm:py-32">
      <span
        className="font-display text-outline pointer-events-none absolute -top-6 text-[clamp(10rem,30vw,22rem)] select-none"
        style={{ transform: `translateX(${flip ? -drift : drift}px)`, [flip ? 'left' : 'right']: '-2rem' }}
        aria-hidden
      >
        {number}
      </span>
      <div className={cx('relative mx-auto grid max-w-6xl items-center gap-14 px-4 sm:px-6 lg:grid-cols-2', flip && 'lg:[&>*:first-child]:order-2')}>
        <div>
          <Reveal>
            <p className="text-xs font-bold tracking-[0.3em] text-lime uppercase">
              {number} · {kicker}
            </p>
          </Reveal>
          <Reveal delay={80}>
            <h2 className="font-display mt-4 text-6xl sm:text-7xl">{title}</h2>
          </Reveal>
          <Reveal delay={160}>
            <p className="mt-6 max-w-lg text-lg leading-relaxed text-muted">{body}</p>
          </Reveal>
          <ul className="mt-8 space-y-3">
            {points.map((p, i) => (
              <Reveal as="li" key={p} delay={220 + i * 70} className="flex items-center gap-3 text-[15px] font-semibold">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-lime/15 text-lime">
                  <Check className="size-3.5" strokeWidth={3} aria-hidden />
                </span>
                {p}
              </Reveal>
            ))}
          </ul>
        </div>
        <Reveal variant="scale" delay={120}>
          {visual}
        </Reveal>
      </div>
    </section>
  );
}

function Device({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="device-glow relative mx-auto w-full max-w-md rounded-[2rem] border border-line bg-surface p-5 shadow-lift sm:p-6">
      <p className="mb-4 text-xs font-bold tracking-[0.2em] text-muted uppercase">{label}</p>
      {children}
    </div>
  );
}

function WorkoutMock() {
  const sets = [
    { kg: 60, reps: 8, rir: 3, done: true },
    { kg: 60, reps: 8, rir: 2, done: true },
    { kg: 60, reps: 7, rir: 1, done: false },
  ];
  return (
    <Device label="Day 2 · Full body B">
      <div className="flex items-center gap-3">
        <span className="flex size-11 items-center justify-center rounded-2xl bg-lime text-night">
          <Dumbbell className="size-5" aria-hidden />
        </span>
        <div>
          <p className="font-display text-3xl">Back squat</p>
          <p className="text-sm text-muted">3 × 6–8 · leave 2 in reserve · rest 2 min</p>
        </div>
      </div>
      <ul className="mt-5 space-y-2">
        {sets.map((s, i) => (
          <li
            key={i}
            className={cx(
              'flex items-center justify-between rounded-2xl border px-4 py-3 tabular-nums',
              s.done ? 'border-line bg-raised' : 'border-lime/60 bg-lime/5',
            )}
          >
            <span className="text-sm font-bold text-muted">Set {i + 1}</span>
            <span className="font-bold">
              {s.kg} kg × {s.reps}
            </span>
            <span className="text-sm text-muted">{s.rir} left</span>
            {s.done ? <Check className="size-4 text-lime" aria-hidden /> : <span className="size-4" />}
          </li>
        ))}
      </ul>
      <div className="mt-5 rounded-2xl bg-blue-soft px-4 py-3 text-sm">
        <span className="font-bold text-blue">Next session:</span> 62.5 kg. Your sets had more in reserve than planned.
      </div>
    </Device>
  );
}

function ParseMock() {
  const { ref, inView } = useInView<HTMLDivElement>({ threshold: 0.4 });
  const typed = useTypewriter(EXAMPLE_TEXT, inView, 42);
  const done = typed.length === EXAMPLE_TEXT.length;
  return (
    <div ref={ref}>
      <Device label="Log food">
        <div className="flex items-center gap-2 rounded-2xl border border-line bg-raised px-4 py-3">
          <UtensilsCrossed className="size-4 shrink-0 text-muted" aria-hidden />
          <p className="min-h-6 flex-1 font-semibold">
            {typed}
            {!done && <span className="ml-0.5 inline-block h-5 w-0.5 translate-y-1 animate-blink bg-lime" aria-hidden />}
          </p>
        </div>
        <ul className={cx('mt-4 space-y-2 transition-opacity duration-500', done ? 'opacity-100' : 'opacity-0')}>
          {EXAMPLE.map((row, i) => (
            <li
              key={row.said}
              className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-raised px-4 py-3"
              style={{ transitionDelay: `${i * 120}ms` }}
            >
              <div className="min-w-0">
                <p className="font-bold">{row.food}</p>
                <p className="text-sm text-muted">
                  “{row.said}” → {row.amount}
                </p>
                {row.guess && <p className="mt-1 text-xs font-bold text-sun">Guessed amount: please check</p>}
              </div>
              <p className="shrink-0 font-bold tabular-nums">{row.kcal} kcal</p>
            </li>
          ))}
        </ul>
      </Device>
    </div>
  );
}

function RingsMock() {
  const { ref, inView } = useInView<HTMLDivElement>({ threshold: 0.4 });
  const k = inView ? 1 : 0;
  return (
    <div ref={ref}>
      <Device label="Today">
        <ActivityRings
          size={180}
          rings={[
            { key: 'eat', label: 'Eat', value: 1640 * k, goal: 2100, unit: 'kcal', color: '#d4ff3a', overIsBad: true },
            { key: 'protein', label: 'Protein', value: 118 * k, goal: 140, unit: 'g', color: '#ff4f9a' },
            { key: 'train', label: 'Train this week', value: 2 * k, goal: 3, unit: 'sessions', color: '#5b84ff' },
          ]}
        >
          <span className="font-display text-3xl">460</span>
          <span className="text-[10px] font-bold tracking-widest uppercase opacity-80">kcal left</span>
        </ActivityRings>
      </Device>
    </div>
  );
}

// ── Sakhi ──────────────────────────────────────────────────────────────────
function SakhiTeaser() {
  return (
    <section className="border-b border-line px-4 py-24 sm:px-6">
      <Reveal variant="scale" className="mx-auto max-w-6xl">
        <div className="relative overflow-hidden rounded-[2rem] bg-blush p-8 text-plum sm:p-12">
          <div className="pointer-events-none absolute -top-24 -right-24 size-80 rounded-full bg-rose/15 blur-3xl" aria-hidden />
          <p className="flex items-center gap-2 text-xs font-bold tracking-[0.3em] text-rose uppercase">
            <Moon className="size-4" aria-hidden /> For women · Sakhi
          </p>
          <h2 className="mt-4 max-w-2xl text-4xl leading-tight font-bold sm:text-5xl">
            Every feature, plus a calm space for your cycle.
          </h2>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-plum-soft">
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
              <div className="h-full rounded-3xl border border-line bg-surface p-6 transition-colors hover:border-lime/40">
                <p className="text-lg font-bold">{e.title}</p>
                <p className="mt-2 text-[15px] leading-relaxed text-muted">{e.body}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

function FinalCta({ onDemo, busy }: { onDemo: () => void; busy: boolean }) {
  return (
    <section className="hero-glow px-4 py-32 text-center sm:px-6">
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
