import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { Button, InlineError } from '@/components/ui';
import { messageOf } from '@/lib/api';
import { useAuth } from '@/lib/auth';

// A real parse from the app (2 roti, ek katori dal aur thoda chawal), shown as a static example.
const EXAMPLE = [
  { said: '2 roti', food: 'Chapati/Roti', amount: '2 × 36 g', kcal: 146, note: null },
  { said: 'ek katori dal', food: 'Washed moong dal', amount: '1 katori, about 150 g', kcal: 75, note: null },
  { said: 'thoda chawal', food: 'Boiled rice', amount: 'half a plate, about 150 g', kcal: 176, note: 'Guessed amount' },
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
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-5xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <Link to="/login" className="rounded-lg px-3 py-2 text-[15px] font-medium text-stone-700 hover:bg-stone-100">
          Sign in
        </Link>
      </header>

      <main className="mx-auto max-w-5xl px-4 sm:px-6">
        <section className="grid items-center gap-10 py-10 md:grid-cols-2 md:py-16">
          <div>
            <h1 className="text-4xl leading-tight font-semibold tracking-tight text-stone-900 sm:text-5xl">
              Log Indian meals the way you say them.
            </h1>
            <p className="mt-5 text-lg leading-relaxed text-stone-700">
              Type “2 roti, ek katori dal aur thoda chawal”. Smarty finds each food in the Indian Nutrient Databank and
              works out the portions. Every week it compares your weigh-ins with what you logged, and sets your
              calorie target from what you actually burn instead of a formula's guess.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button onClick={tryDemo} loading={busy}>
                Try the demo
              </Button>
              <Button variant="secondary" onClick={() => navigate('/register')}>
                Create an account
              </Button>
            </div>
            <p className="mt-3 text-sm text-stone-500">
              The demo opens an account with 8 weeks of simulated logs. No sign-up needed.
            </p>
            <div className="mt-3 max-w-md">
              <InlineError message={error} />
            </div>
          </div>

          <figure className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <figcaption className="text-sm font-medium text-stone-500">Example</figcaption>
            <p className="mt-2 rounded-lg bg-stone-100 px-3 py-2.5 text-[15px] text-stone-800">
              2 roti, ek katori dal aur thoda chawal
            </p>
            <ul className="mt-4 divide-y divide-stone-100">
              {EXAMPLE.map((row) => (
                <li key={row.said} className="flex items-start justify-between gap-4 py-3">
                  <div>
                    <p className="font-medium text-stone-900">{row.food}</p>
                    <p className="text-sm text-stone-600">
                      “{row.said}” → {row.amount}
                    </p>
                    {row.note && <p className="mt-1 text-sm text-amber-800">{row.note}: please check</p>}
                  </div>
                  <p className="shrink-0 font-medium text-stone-900 tabular-nums">{row.kcal} kcal</p>
                </li>
              ))}
            </ul>
            <div className="mt-2 flex justify-between border-t border-stone-200 pt-3 font-semibold">
              <span>Total</span>
              <span className="tabular-nums">397 kcal</span>
            </div>
          </figure>
        </section>

        <section className="grid gap-6 border-t border-stone-200 py-12 md:grid-cols-3">
          <div>
            <h2 className="text-lg font-semibold">Understands how you eat</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-stone-700">
              Hindi and English number words, katori, plate and glass, combos like rajma chawal. In 40 held-out test
              meals it picked the right food for 94% of the items. When it is unsure, it tells you.
            </p>
          </div>
          <div>
            <h2 className="text-lg font-semibold">Learns your real burn</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-stone-700">
              In a simulation of 500 people, adaptive targets kept weight change closer to the goal than a fixed
              formula (average miss 0.22 vs 0.45 kg a week). That is a simulation, not a clinical trial.
            </p>
          </div>
          <div>
            <h2 className="text-lg font-semibold">Honest about the data</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-stone-700">
              286 of the 1,014 Indian Nutrient Databank recipes have suspicious numbers, mostly fried foods with all
              the frying oil counted. Smarty shows a warning on those instead of hiding the problem.
            </p>
          </div>
        </section>
      </main>

      <footer className="border-t border-stone-200 py-6 text-center text-sm text-stone-500">
        Food data: Indian Nutrient Databank (INDB) and USDA FoodData Central. Not medical advice.
      </footer>
    </div>
  );
}
