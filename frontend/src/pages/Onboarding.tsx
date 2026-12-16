import { ArrowLeft } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { Mascot, type Mood } from '@/components/Mascot';
import { DEFAULT_RATE, RATES } from '@/components/ProfileForm';
import { birthYearError } from '@/lib/age';
import { Button, Field, InlineError, Input, ProgressBar, cx, radioGroupKeys } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { useAuth, useUser } from '@/lib/auth';
import { ACTIVITY_LABELS } from '@/lib/format';
import type { Activity, GoalKind, Sex, TrainingGoal } from '@/lib/types';

type TrainingAim = TrainingGoal | 'none';

const TRAINING_AIMS: { value: TrainingAim; label: string; blurb: string }[] = [
  { value: 'muscle', label: 'Build muscle', blurb: '8-12 reps, about 90 s rest' },
  { value: 'strength', label: 'Get stronger', blurb: '4-6 heavy reps, about 3 min rest' },
  { value: 'fat_loss', label: 'Lose fat', blurb: '10-15 reps, short rests; diet does most of the work' },
  { value: 'fitness', label: 'General fitness', blurb: '8-12 reps, comfortable effort' },
  { value: 'none', label: 'Just food for now', blurb: 'Skip the trainer; you can turn it on anytime on Train' },
];

const AIM_DEFAULT_DIET: Record<TrainingAim, { goal: GoalKind; rate: number }> = {
  muscle: { goal: 'gain', rate: 0.25 },
  fat_loss: { goal: 'lose', rate: 0.5 },
  strength: { goal: 'maintain', rate: 0 },
  fitness: { goal: 'maintain', rate: 0 },
  none: { goal: 'maintain', rate: 0 },
};

const STEPS: { title: string; mood: Mood; say: string }[] = [
  { title: 'First, who’s eating?', mood: 'waving', say: 'Namaste! I’m Dabbu. Five quick questions and I’ll set your first target.' },
  { title: 'Your body today', mood: 'thinking', say: 'These go into the starting formula. I replace it with your own data in a few weeks.' },
  { title: 'How active are you?', mood: 'happy', say: 'A rough answer is fine: your weigh-ins correct it later.' },
  { title: 'What are you training for?', mood: 'cheering', say: 'This sets up your weekly workouts and suggests a matching eating pace.' },
  { title: 'What’s the goal?', mood: 'cheering', say: 'Pick a pace. I never plan more than 1% of your weight a week.' },
];

/** One big tappable option in a radio group. */
function Choice({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={active}
      tabIndex={active ? 0 : -1}
      onClick={onClick}
      className={cx(
        'w-full rounded-xl border-2 border-ink px-4 py-3 text-left text-[15px] font-semibold transition-transform',
        active ? 'bg-lime shadow-pop-sm' : 'bg-white hover:-translate-y-0.5',
      )}
    >
      {children}
    </button>
  );
}

export function Onboarding() {
  const user = useUser();
  const { setUser, signOut } = useAuth();
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [name, setName] = useState(user.name);
  const [sex, setSex] = useState<Sex>(user.sex ?? 'female');
  const [birthYear, setBirthYear] = useState(user.birth_year ? String(user.birth_year) : '');
  const [height, setHeight] = useState(user.height_cm ? String(user.height_cm) : '');
  const [weight, setWeight] = useState('');
  const [activity, setActivity] = useState<Activity>(user.activity ?? 'light');
  const [trainingAim, setTrainingAim] = useState<TrainingAim>('fitness');
  const [goal, setGoal] = useState<GoalKind>(user.goal_kind ?? 'maintain');
  const [rate, setRate] = useState<number>(user.goal_rate_kg_per_week ?? DEFAULT_RATE[user.goal_kind ?? 'maintain']);
  const [paceEdited, setPaceEdited] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstStep = useRef(true);

  // Each step remounts the form, so focus would fall back to <body>. Steps with a text field autofocus it;
  // for the others, move focus to the step's heading so keyboard and screen-reader users land on it.
  useEffect(() => {
    if (firstStep.current) {
      firstStep.current = false;
      return;
    }
    if (!formRef.current?.contains(document.activeElement)) headingRef.current?.focus();
  }, [step]);

  function validate(at: number): Record<string, string> {
    const e: Record<string, string> = {};
    if (at === 0 && !name.trim()) e.name = 'Enter your name.';
    if (at === 1) {
      const by = Number(birthYear);
      const yearError = birthYearError(by);
      if (yearError) e.birthYear = yearError;
      if (!(Number(height) >= 120 && Number(height) <= 230)) e.height = 'Enter your height in centimetres (120 to 230).';
      if (!(Number(weight) >= 30 && Number(weight) <= 300)) e.weight = 'Enter your weight in kilograms (30 to 300).';
    }
    return e;
  }

  async function next(e: FormEvent) {
    e.preventDefault();
    const found = validate(step);
    setErrors(found);
    if (Object.keys(found).length) return;
    if (step < STEPS.length - 1) {
      setStep(step + 1);
      return;
    }
    setBusy(true);
    setFormError(null);
    try {
      const updated = await api.saveProfile({
        name: name.trim(),
        sex,
        birth_year: Number(birthYear),
        height_cm: Number(height),
        weight_kg: Number(weight),
        activity,
        goal_kind: goal,
        goal_rate_kg_per_week: goal === 'maintain' ? 0 : rate,
      });
      if (trainingAim !== 'none') {
        const def = AIM_DEFAULT_DIET[trainingAim];
        const effectiveRate = goal === 'maintain' ? 0 : rate;
        const matchesDefault = goal === def.goal && effectiveRate === def.rate;
        await api.saveTrainingProfile({
          goal: trainingAim,
          experience: 'beginner',
          days_per_week: 3,
          session_minutes: 45,
          equipment: 'none',
          avoid: [],
          sync_diet: matchesDefault,
        });
      }
      setUser(updated);
      navigate('/');
    } catch (err) {
      setFormError(messageOf(err));
      setBusy(false);
    }
  }

  const s = STEPS[step];
  return (
    <div className="paper-dots min-h-dvh">
      <div className="mx-auto max-w-xl px-4 py-8">
        <div className="mb-6 flex items-center justify-between">
          <Logo />
          <button type="button" onClick={signOut} className="text-sm font-bold underline underline-offset-2">
            Sign out
          </button>
        </div>
        <ProgressBar value={step + 1} max={STEPS.length} tone="pink" overIsBad={false} label="Setup progress" />
        <p className="mt-2 text-sm font-bold text-ink-soft">
          Step {step + 1} of {STEPS.length}
        </p>

        <div className="mt-6 flex items-end gap-3">
          <Mascot key={step} mood={s.mood} size={96} className="shrink-0" />
          <p className="animate-pop-in relative mb-4 rounded-2xl border-2 border-ink bg-white px-4 py-3 text-[15px] font-semibold shadow-pop-sm">
            {s.say}
          </p>
        </div>

        <form
          key={step}
          ref={formRef}
          onSubmit={next}
          noValidate
          className="animate-pop-in mt-4 space-y-5 rounded-2xl border-2 border-ink bg-white p-5 shadow-pop sm:p-6"
        >
          <h1 ref={headingRef} tabIndex={-1} className="text-2xl font-extrabold tracking-tight outline-none">
            {s.title}
          </h1>

          {step === 0 && (
            <>
              <Field label="Your name" htmlFor="ob-name" error={errors.name}>
                <Input id="ob-name" autoFocus value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
              </Field>
              <div className="space-y-1.5">
                <p className="text-sm font-bold">Sex</p>
                <div role="radiogroup" onKeyDown={radioGroupKeys} aria-label="Sex" className="grid grid-cols-2 gap-2">
                  <Choice active={sex === 'female'} onClick={() => setSex('female')}>
                    Female
                  </Choice>
                  <Choice active={sex === 'male'} onClick={() => setSex('male')}>
                    Male
                  </Choice>
                </div>
                <p className="text-sm text-ink-soft">
                  Used by the calorie formula for your starting estimate, and to open Sakhi, the section for adult women.
                </p>
              </div>
            </>
          )}

          {step === 1 && (
            <div className="grid gap-5 sm:grid-cols-3">
              <Field label="Birth year" htmlFor="ob-year" error={errors.birthYear}>
                <Input id="ob-year" autoFocus inputMode="numeric" placeholder="1998" value={birthYear} onChange={(e) => setBirthYear(e.target.value)} />
              </Field>
              <Field label="Height (cm)" htmlFor="ob-height" error={errors.height}>
                <Input id="ob-height" inputMode="decimal" placeholder="165" value={height} onChange={(e) => setHeight(e.target.value)} />
              </Field>
              <Field label="Weight (kg)" htmlFor="ob-weight" error={errors.weight}>
                <Input id="ob-weight" inputMode="decimal" placeholder="68.5" value={weight} onChange={(e) => setWeight(e.target.value)} />
              </Field>
            </div>
          )}

          {step === 2 && (
            <div role="radiogroup" onKeyDown={radioGroupKeys} aria-label="Activity level" className="space-y-2">
              {(Object.keys(ACTIVITY_LABELS) as Activity[]).map((a) => (
                <Choice key={a} active={activity === a} onClick={() => setActivity(a)}>
                  {ACTIVITY_LABELS[a]}
                </Choice>
              ))}
            </div>
          )}

          {step === 3 && (
            <div role="radiogroup" onKeyDown={radioGroupKeys} aria-label="Training aim" className="space-y-2">
              {TRAINING_AIMS.map((a) => (
                <Choice
                  key={a.value}
                  active={trainingAim === a.value}
                  onClick={() => {
                    setTrainingAim(a.value);
                    if (!paceEdited) {
                      const def = AIM_DEFAULT_DIET[a.value];
                      setGoal(def.goal);
                      setRate(def.rate);
                    }
                  }}
                >
                  <span className="block">{a.label}</span>
                  <span className="block text-xs font-normal text-ink-soft">{a.blurb}</span>
                </Choice>
              ))}
            </div>
          )}

          {step === 4 && (
            <>
              <div role="radiogroup" onKeyDown={radioGroupKeys} aria-label="Goal" className="grid grid-cols-3 gap-2">
                {(['lose', 'maintain', 'gain'] as GoalKind[]).map((g) => (
                  <Choice
                    key={g}
                    active={goal === g}
                    onClick={() => {
                      setPaceEdited(true);
                      setGoal(g);
                      if (!RATES[g].some((r) => r.value === rate)) setRate(DEFAULT_RATE[g]);
                    }}
                  >
                    {{ lose: 'Lose', maintain: 'Maintain', gain: 'Gain' }[g]}
                  </Choice>
                ))}
              </div>
              {goal !== 'maintain' && (
                <div role="radiogroup" onKeyDown={radioGroupKeys} aria-label="Pace" className="space-y-2">
                  <p className="text-sm font-bold">How fast?</p>
                  {RATES[goal].map((r) => (
                    <Choice
                      key={r.value}
                      active={rate === r.value}
                      onClick={() => {
                        setPaceEdited(true);
                        setRate(r.value);
                      }}
                    >
                      {r.label}
                    </Choice>
                  ))}
                </div>
              )}
              <p className="text-sm text-ink-soft">
                Your first target comes from the Mifflin-St Jeor formula, which can be off by a few hundred calories for
                any one person. After two to four weeks of logging and weighing in, Smarty switches to your own data.
              </p>
            </>
          )}

          <InlineError message={formError} />
          <div className="flex items-center justify-between gap-3">
            {step > 0 ? (
              <Button variant="ghost" onClick={() => setStep(step - 1)}>
                <ArrowLeft className="size-4" aria-hidden /> Back
              </Button>
            ) : (
              <span />
            )}
            <Button type="submit" loading={busy} size="lg">
              {step < STEPS.length - 1 ? 'Next' : 'Set my target'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
