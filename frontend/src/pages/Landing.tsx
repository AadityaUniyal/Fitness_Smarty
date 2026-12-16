import { ArrowDown, ArrowRight, Check, Pause, Play, X } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { Mascot, type Mood } from '@/components/Mascot';
import { CountUp, Reveal, useInView, useTypewriter } from '@/components/motion';
import { Button, ButtonLink, cx } from '@/components/ui';
import { messageOf } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { CLAIMS, ENGINEERING, type Stat } from '@/lib/claims';

// A real parse from the app, shown as a static example.
const EXAMPLE_TEXT = '2 roti, ek katori dal aur thoda chawal';
const EXAMPLE = [
  { said: '2 roti', food: 'Chapati/Roti', amount: '2 × 36 g', kcal: 146, guess: false },
  { said: 'ek katori dal', food: 'Washed moong dal', amount: '1 katori ≈ 150 g', kcal: 75, guess: false },
  { said: 'thoda chawal', food: 'Boiled rice', amount: 'half plate ≈ 150 g', kcal: 176, guess: true },
];

// Each phrase was run through the parser and comes back with the right foods.
const PHRASES = [
  '2 roti, ek katori dal aur thoda chawal',
  'poha with curd and chai',
  '1 plate rajma chawal',
  'ek glass doodh',
  'do paratha aur dahi',
  '3 idli sambar',
  'masala dosa',
  'chole bhature',
];

export function Landing() {
  const { startDemo } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
    <div className="overflow-x-clip">
      <header className="sticky top-0 z-30 border-b-2 border-ink bg-paper/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <nav className="flex items-center gap-2">
            <Link to="/login" viewTransition className="rounded-full px-3 py-1.5 font-bold hover:bg-ink/5">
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
      <Problems />
      <Story />
      <Proof />
      <UnderTheHood />
      <FinalCta onDemo={tryDemo} busy={busy} />
      {error && <Toast message={error} onClose={() => setError(null)} />}

      <footer className="border-t-2 border-ink bg-ink px-4 py-8 text-center text-sm text-paper/80">
        <p>
          Food data: Indian Nutrient Databank (INDB) and USDA FoodData Central (SR Legacy). Smarty is a student project,
          not medical advice.
        </p>
        <p className="mt-2">
          <Link to="/privacy" className="font-bold text-paper underline underline-offset-4">
            Privacy: what Smarty stores and where
          </Link>
        </p>
      </footer>
    </div>
  );
}

// ── 1. Hero ────────────────────────────────────────────────────────────────
// The demo can be started from three places on a long page, so its error is a fixed toast that shows
// wherever the visitor clicked rather than an inline message they may have scrolled past.
function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div
      role="alert"
      className="animate-pop-in fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-start gap-3 rounded-2xl border-2 border-ink bg-tomato-soft p-4 shadow-pop"
    >
      <p className="flex-1 font-semibold">Couldn’t open the demo: {message}</p>
      <button type="button" onClick={onClose} aria-label="Dismiss" className="rounded-full p-1 hover:bg-ink/10">
        <X className="size-5" aria-hidden />
      </button>
    </div>
  );
}

function Hero({ onDemo, busy }: { onDemo: () => void; busy: boolean }) {
  const { ref, inView } = useInView<HTMLDivElement>({ threshold: 0.3 });
  const typed = useTypewriter(EXAMPLE_TEXT, inView, 45);
  const done = typed.length === EXAMPLE_TEXT.length;
  return (
    <section className="paper-dots border-b-2 border-ink">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-14 sm:px-6 md:grid-cols-2 md:py-20">
        <div>
          <p className="inline-block -rotate-2 rounded-full border-2 border-ink bg-sun px-3 py-1 text-sm font-extrabold shadow-pop-sm">
            Gym trainer + diet planner
          </p>
          <h1 className="mt-5 text-6xl leading-[0.95] font-extrabold tracking-tight sm:text-7xl">
            Bolo <span className="bg-pink px-2 [box-decoration-break:clone]">kya</span> khaaya.
          </h1>
          <p className="mt-6 max-w-lg text-lg leading-relaxed">
            Smarty builds your workouts, plans your meals for your goal, and adjusts both from what you lift, eat and
            weigh. Log food the way you’d say it: it finds each dish in the Indian Nutrient Databank and works out the
            katori and the plate.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button size="lg" onClick={onDemo} loading={busy}>
              Try the demo <ArrowRight className="size-5" aria-hidden />
            </Button>
            <ButtonLink to="/register" variant="secondary" size="lg">
              Create an account
            </ButtonLink>
          </div>
          <p className="mt-3 text-sm text-ink-soft">The demo opens an account with 8 weeks of simulated logs. No sign-up.</p>
        </div>

        <div ref={ref} className="relative mt-16 md:mt-10">
          <Mascot mood="waving" size={110} className="absolute -top-[6.5rem] right-6 z-10" />
          <figure className="relative rotate-1 rounded-3xl border-2 border-ink bg-white p-5 shadow-pop-lg">
            <figcaption className="text-sm font-extrabold text-ink-soft">Live example</figcaption>
            <p className="mt-2 min-h-[3.25rem] rounded-xl border-2 border-ink bg-cream px-3 py-2.5 text-lg font-semibold">
              {typed}
              {!done && <span className="ml-0.5 inline-block h-5 w-0.5 translate-y-1 animate-blink bg-ink" aria-hidden />}
            </p>
            <ul className="mt-4 space-y-2" aria-live="polite">
              {done &&
                EXAMPLE.map((row, i) => (
                  <li
                    key={row.said}
                    className="animate-pop-in flex items-start justify-between gap-3 rounded-xl border-2 border-ink bg-lime-soft px-3 py-2"
                    style={{ animationDelay: `${i * 160}ms` }}
                  >
                    <div>
                      <p className="font-extrabold">{row.food}</p>
                      <p className="text-sm">
                        “{row.said}” → {row.amount}
                      </p>
                      {row.guess && (
                        <p className="mt-1 inline-block rounded-full border-2 border-ink bg-sun px-2 text-xs font-bold">
                          Guessed amount: please check
                        </p>
                      )}
                    </div>
                    <p className="shrink-0 font-extrabold tabular-nums">{row.kcal} kcal</p>
                  </li>
                ))}
            </ul>
            {done && (
              <div className="animate-pop-in mt-3 flex justify-between border-t-2 border-dashed border-ink/30 pt-3 text-lg font-extrabold" style={{ animationDelay: '520ms' }}>
                <span>Total</span>
                <span className="tabular-nums">397 kcal</span>
              </div>
            )}
          </figure>
        </div>
      </div>
      <div className="flex justify-center pb-6">
        <ArrowDown className="size-6 animate-bob" aria-hidden />
      </div>
    </section>
  );
}

// ── 2. Marquee ─────────────────────────────────────────────────────────────
// Moving content needs a way to stop it (WCAG 2.2.2): it pauses on hover or keyboard focus, and the
// button stops it for good. Screen readers get the phrases once, as a plain list.
function Marquee() {
  const [paused, setPaused] = useState(false);
  const row = [...PHRASES, ...PHRASES];
  return (
    <div className="group relative overflow-hidden border-b-2 border-ink bg-lime py-4">
      <ul className="sr-only">
        {PHRASES.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
      <div
        aria-hidden
        className={cx(
          'flex w-max animate-marquee gap-4 group-focus-within:[animation-play-state:paused] group-hover:[animation-play-state:paused]',
          paused && '[animation-play-state:paused]',
        )}
      >
        {row.map((p, i) => (
          <span key={i} className="rounded-full border-2 border-ink bg-white px-4 py-1.5 text-lg font-bold whitespace-nowrap shadow-pop-sm">
            “{p}”
          </span>
        ))}
      </div>
      <button
        type="button"
        onClick={() => setPaused((v) => !v)}
        aria-pressed={paused}
        aria-label={paused ? 'Play the phrase ticker' : 'Pause the phrase ticker'}
        className="absolute top-1/2 right-3 flex size-9 -translate-y-1/2 items-center justify-center rounded-full border-2 border-ink bg-white shadow-pop-sm"
      >
        {paused ? <Play className="size-4" aria-hidden /> : <Pause className="size-4" aria-hidden />}
      </button>
    </div>
  );
}

// ── 3. The problem ─────────────────────────────────────────────────────────
function Problems() {
  const cards = [
    {
      tone: 'bg-pink-soft',
      rot: '-rotate-1',
      title: 'Apps don’t speak thali',
      body: 'Most trackers want “1 cup cooked lentils”. Nobody eats like that. You eat ek katori dal.',
    },
    {
      tone: 'bg-blue-soft',
      rot: 'rotate-1',
      title: 'Formulas guess your burn',
      body: 'Calorie formulas can be off by a few hundred kcal a day for any one person, and they never learn.',
    },
    {
      tone: 'bg-sun-soft',
      rot: '-rotate-1',
      title: 'Bad data hides',
      body: `${CLAIMS.flagged.value} of the ${CLAIMS.flagged.of} INDB recipes have suspicious numbers. Most apps show them as if they were fine.`,
    },
  ];
  return (
    <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
      <Reveal>
        <h2 className="max-w-2xl text-4xl font-extrabold tracking-tight sm:text-5xl">Calorie apps weren’t built for how India eats.</h2>
      </Reveal>
      <div className="mt-10 grid gap-6 md:grid-cols-3">
        {cards.map((c, i) => (
          <Reveal key={c.title} delay={i * 100} variant="scale">
            <div className={cx('h-full rounded-2xl border-2 border-ink p-6 shadow-pop', c.tone, c.rot)}>
              <h3 className="text-xl font-extrabold">{c.title}</h3>
              <p className="mt-2 leading-relaxed">{c.body}</p>
            </div>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

// ── 4. Scrollytelling: a sticky phone that changes as the steps scroll by ──
const STEPS: { title: string; body: string; mood: Mood; screen: () => ReactNode }[] = [
  {
    title: '1. Say it like you’d say it',
    body: 'Hindi or English number words, katori, plate, glass, combos like rajma chawal. No LLM: a deterministic parser, so the same words always give the same answer.',
    mood: 'waving',
    screen: () => (
      <div className="space-y-2">
        <p className="text-xs font-extrabold text-ink-soft">What did you eat?</p>
        <p className="rounded-xl border-2 border-ink bg-cream p-2 text-sm font-semibold">chole bhature</p>
        <p className="rounded-lg border-2 border-ink bg-pink px-2 py-1 text-center text-sm font-bold">Find foods</p>
      </div>
    ),
  },
  {
    title: '2. Check what it found',
    body: 'Every item shows the food, the grams and how sure Smarty is. Guessed amounts and suspicious database rows are flagged, never hidden.',
    mood: 'thinking',
    screen: () => (
      <div className="space-y-2">
        {[
          ['Chickpea curry', '120 g', false],
          ['Bhatura', '146 g', true],
        ].map(([food, amount, guess]) => (
          <div key={String(food)} className="rounded-xl border-2 border-ink bg-lime-soft p-2 text-sm">
            <p className="font-extrabold">{food}</p>
            <p>{amount}</p>
            {guess && <p className="mt-1 inline-block rounded-full border-2 border-ink bg-sun px-1.5 text-[11px] font-bold">Please check</p>}
          </div>
        ))}
      </div>
    ),
  },
  {
    title: '3. Weigh in most mornings',
    body: 'Daily weight jumps around by a kilo with water and salt. Smarty smooths it into a trend, so one salty dinner doesn’t panic anyone.',
    mood: 'happy',
    screen: () => (
      <svg viewBox="0 0 160 90" className="w-full" aria-hidden>
        {[62, 55, 66, 52, 58, 47, 54, 44, 50, 40, 46, 37].map((y, i) => (
          <circle key={i} cx={8 + i * 13} cy={y} r="3.5" fill="#ff5ca8" stroke="#121212" strokeWidth="1.5" />
        ))}
        <path d="M8 60 C 50 56, 100 46, 151 40" fill="none" stroke="#121212" strokeWidth="3.5" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    title: '4. The coach adapts every Monday',
    body: 'It compares what you logged with how your weight actually moved, works out what you really burn, and resets your target. Each change comes with the reasons.',
    mood: 'cheering',
    screen: () => (
      <div className="space-y-2 text-sm">
        <p className="rounded-xl border-2 border-ink bg-blue p-2 font-bold text-white">Weekly check-in</p>
        <p className="font-semibold">Target this week</p>
        <p className="text-2xl font-extrabold">1,720 kcal</p>
        <p className="text-xs">You lost slower than planned on what you logged, so your burn is lower than the formula said.</p>
      </div>
    ),
  },
];

function Story() {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return;
    // A step becomes active when it crosses the middle band of the viewport.
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.step));
      },
      { rootMargin: '-45% 0px -45% 0px' },
    );
    refs.current.forEach((el) => el && observer.observe(el));
    return () => observer.disconnect();
  }, []);

  return (
    <section className="border-y-2 border-ink bg-cream">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <Reveal>
          <h2 className="text-4xl font-extrabold tracking-tight sm:text-5xl">How a week with Smarty goes</h2>
        </Reveal>
        <div className="mt-12 grid gap-10 md:grid-cols-2">
          <div className="hidden md:block">
            <div className="sticky top-28">
              <Phone step={active} />
            </div>
          </div>
          <div>
            {STEPS.map((s, i) => (
              <div
                key={s.title}
                ref={(el) => {
                  refs.current[i] = el;
                }}
                data-step={i}
                className="flex min-h-[70vh] flex-col justify-center py-8 md:min-h-[80vh]"
              >
                <div className={cx('transition-opacity duration-500', active === i ? 'opacity-100' : 'md:opacity-60')}>
                  <h3 className="text-3xl font-extrabold">{s.title}</h3>
                  <p className="mt-3 max-w-md text-lg leading-relaxed">{s.body}</p>
                  <div className="mt-6 md:hidden">
                    <Phone step={i} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

function Phone({ step }: { step: number }) {
  const s = STEPS[step];
  return (
    <div className="mx-auto w-64">
      <div className="rounded-[2.5rem] border-[3px] border-ink bg-ink p-2.5 shadow-pop-lg">
        <div className="relative h-[26rem] overflow-hidden rounded-[2rem] bg-paper p-4">
          <div className="mx-auto mb-4 h-1.5 w-16 rounded-full bg-ink/80" />
          <div className="flex items-center gap-2">
            <Mascot mood={s.mood} size={44} animate={false} title="" />
            <p className="text-sm font-extrabold">Step {step + 1} of 4</p>
          </div>
          <div key={step} className="animate-pop-in mt-4">
            {s.screen()}
          </div>
          <p className="absolute right-0 bottom-3 left-0 text-center text-[11px] font-semibold text-ink-soft">Illustration</p>
        </div>
      </div>
    </div>
  );
}

// ── 5. Proof ───────────────────────────────────────────────────────────────
function Proof() {
  const stats: { tone: string; claim: Stat }[] = [
    { tone: 'bg-lime', claim: CLAIMS.parser },
    { tone: 'bg-pink', claim: CLAIMS.coach },
    { tone: 'bg-sun', claim: CLAIMS.flaggedStat },
    { tone: 'bg-blue text-white', claim: CLAIMS.foods },
  ];
  return (
    <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
      <Reveal>
        <h2 className="text-4xl font-extrabold tracking-tight sm:text-5xl">Numbers, with the fine print</h2>
        <p className="mt-3 max-w-2xl text-lg">Every figure comes from an evaluation script in the repository. Footnotes say exactly what was measured.</p>
      </Reveal>
      <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map(({ tone, claim }, i) => (
          <Reveal key={claim.label} delay={i * 90} variant="scale">
            <div className={cx('flex h-full flex-col rounded-2xl border-2 border-ink p-5 shadow-pop', tone)}>
              <p className="text-5xl font-extrabold tabular-nums">
                {claim.prefix}
                <CountUp value={claim.value} decimals={claim.decimals} />
                {claim.suffix}
              </p>
              <p className="mt-2 text-lg font-extrabold">{claim.label}</p>
              <p className="mt-auto pt-3 text-sm leading-snug opacity-90">{claim.footnote}</p>
            </div>
          </Reveal>
        ))}
      </div>
    </section>
  );
}

// ── 6. Under the hood ──────────────────────────────────────────────────────
function UnderTheHood() {
  return (
    <section className="border-y-2 border-ink bg-ink text-paper">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <Reveal>
          <h2 className="text-4xl font-extrabold tracking-tight sm:text-5xl">Under the hood</h2>
          <p className="mt-3 max-w-2xl text-lg text-paper/80">For the curious, and for anyone reviewing the code.</p>
        </Reveal>
        <div className="mt-10 grid gap-5 md:grid-cols-2">
          {ENGINEERING.map((item, i) => (
            <Reveal key={item.title} delay={(i % 2) * 90} variant={i % 2 ? 'right' : 'left'}>
              <div className="h-full rounded-2xl border-2 border-paper/80 p-5">
                <h3 className="flex items-center gap-2 text-lg font-extrabold">
                  <Check className="size-5 shrink-0 rounded-full bg-lime p-0.5 text-ink" strokeWidth={3} aria-hidden />
                  {item.title}
                </h3>
                <p className="mt-2 leading-relaxed text-paper/85">{item.body}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── 7. Call to action ──────────────────────────────────────────────────────
function FinalCta({ onDemo, busy }: { onDemo: () => void; busy: boolean }) {
  return (
    <section className="paper-dots">
      <div className="mx-auto flex max-w-3xl flex-col items-center px-4 py-24 text-center">
        <Reveal variant="scale">
          <Mascot mood="cheering" size={150} />
        </Reveal>
        <h2 className="mt-4 text-5xl font-extrabold tracking-tight">Chalo, shuru karein?</h2>
        <p className="mt-3 text-lg">Open the demo and look around. It takes a second and needs no email.</p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Button size="lg" onClick={onDemo} loading={busy}>
            Try the demo
          </Button>
          <ButtonLink to="/register" variant="secondary" size="lg">
            Create an account
          </ButtonLink>
        </div>
      </div>
    </section>
  );
}
